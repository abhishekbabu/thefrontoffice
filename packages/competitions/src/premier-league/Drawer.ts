import {
  Details,
  Make,
  type PlayerDetail,
  type ProjectionLog,
  Py,
  type RoleDependence,
  type Stat,
  type StatRow,
  type StatTable,
  type Tone,
} from "@fo/domain"
import { Fpl, type FplFailure, FplClient, type Summaries } from "@fo/platforms"
import { Effect } from "effect"
import { records } from "../shared/Accuracy"
import * as Dates from "../shared/Dates"
import { HARD_FIXTURE } from "./League"
import * as News from "./News"
import * as Outlook from "./Outlook"
import * as Pregame from "./Pregame"
import { DEFENSIVE_THRESHOLDS, fixturesByClub } from "./Rules"
import { fixtureText } from "./Views"

/**
 * The drawer that opens on an FPL player (`premier_league/drawer.py`): his
 * week, his season match by match, the gameweeks ahead and the seasons before.
 * The one view that reaches past the bootstrap catalog: his own page.
 */

/** Keyed by Opta's code, not the element id. */
export const portraitUrl = (code: number) => `https://resources.premierleague.com/premierleague/photos/players/250x250/p${code}.png`
/** Filed under the club's media `code`, not its bootstrap `id`. */
export const badgeUrl = (code: number) => `https://resources.premierleague.com/premierleague/badges/70/t${code}.png`

/** Two back plus the one in progress is three columns. */
export const PAST_SEASON_LIMIT = 2

export const WEEK_TAB = "This week"
export const GAME_LOG_TAB = "Game log"
export const FIXTURES_TAB = "Fixtures"
export const SEASONS_TAB = "Seasons"

/** The top of FPL's 1-5 scale it colours as a kind fixture. */
export const EASY_FIXTURE = 2
/** Where FPL's price progress triggers a move. */
export const PRICE_MOVE = 100
export const HAUL = 10
export const BLANK_RETURN = 2

type Measure = readonly [string, (game: Fpl.PlayerGame) => number]

/** What each position is scored on in a match, after its points and minutes: a forward reads as a midfielder. */
export const GAME_LOG_COLUMNS: Readonly<Record<string, ReadonlyArray<Measure>>> = {
  GKP: [
    ["CS", (g) => g.cleanSheets],
    ["GC", (g) => g.goalsConceded],
    ["Sv", (g) => g.saves],
    ["Bon", (g) => g.bonus],
  ],
  DEF: [
    ["G", (g) => g.goals],
    ["A", (g) => g.assists],
    ["CS", (g) => g.cleanSheets],
    ["DC", (g) => g.defensiveContribution],
    ["Bon", (g) => g.bonus],
  ],
  MID: [
    ["G", (g) => g.goals],
    ["A", (g) => g.assists],
    ["DC", (g) => g.defensiveContribution],
    ["Bon", (g) => g.bonus],
  ],
}

const NONE: Fpl.PlayerSummary = { games: [], past: [] }

const warnWithout = <A>(what: string, fallback: A) => (error: FplFailure) => Effect.as(Effect.logWarning(`${what}: ${error.detail}`), fallback)

/** Every club in full, keyed by the abbreviation a player carries; none where the bootstrap will not load. */
const clubsOf = Effect.flatMap(FplClient, (client) =>
  client.clubs.pipe(Effect.catch(warnWithout("Continuing without club names", new Map<string, Fpl.Club>() as ReadonlyMap<string, Fpl.Club>))),
)

const inFull = (clubs: ReadonlyMap<string, Fpl.Club>) => (shortName: string) => clubs.get(shortName)?.name ?? shortName

/** His own page, or nothing where it will not load: a drawer without a log still has the week. */
const summary = (player: Fpl.Player) =>
  Effect.flatMap(FplClient, (client) =>
    client.playerSummaries([player.id]).pipe(
      Effect.flatMap((batch: Summaries) => {
        const failure = batch.failures.get(player.id)
        return failure !== undefined ? Effect.fail(failure) : Effect.succeed(batch.values.get(player.id) ?? NONE)
      }),
      Effect.catch(warnWithout(`Continuing without ${player.name}'s game log and past seasons`, NONE)),
    ),
  )

const better = (label: string, value: string, more: "higher" | "lower" = "higher") => Make.stat({ label, value, better: more })

/** Opta's expected numbers and the defensive contribution, as far as his position is scored on them. */
export const underlying = (player: Fpl.Player, games: ReadonlyArray<Fpl.PlayerGame>): ReadonlyArray<Stat> => {
  const position = player.position
  const stats: Array<Stat> = []
  if (position !== "GKP") {
    stats.push(better("xG", Py.fixed(player.expectedGoals, 2)), better("xA", Py.fixed(player.expectedAssists, 2)))
  }
  if (position === "MID" || position === "FWD") stats.push(better("xGI", Py.fixed(player.expectedGoalInvolvements, 2)))
  if (position === "GKP" || position === "DEF") stats.push(better("xGC", Py.fixed(player.expectedGoalsConceded, 2), "lower"))
  if (position === "GKP") {
    const per90 = player.minutes ? (player.saves * 90) / player.minutes : 0
    stats.push(better("Saves/90", Py.fixed(per90, 1)))
  }
  const threshold = DEFENSIVE_THRESHOLDS[position]
  if (threshold !== undefined) {
    const played = games.filter((g) => g.minutes > 0)
    const reached = played.filter((g) => g.defensiveContribution >= threshold).length
    stats.push(
      better("DC/90", Py.fixed(player.defensiveContributionPer90, 1)),
      better(`DC ${threshold}+`, `${reached} of ${played.length}`),
    )
  }
  return stats
}

/** Where his price goes next: locked after a move, likely tonight, or how far towards one. */
export const priceMove = (player: Fpl.Player): Stat => {
  const label = "Next move"
  if (player.priceLockedUntil !== null) {
    return Make.stat({ label, value: `locked until ${Dates.weekdayDayMonth(Dates.utcDay(player.priceLockedUntil))}` })
  }
  const tonight = player.priceTonight
  if (tonight !== null && tonight >= PRICE_MOVE) return Make.stat({ label, value: "rise likely tonight", tone: "good" })
  if (tonight !== null && tonight <= -PRICE_MOVE) return Make.stat({ label, value: "fall likely tonight", tone: "warning" })
  const progress = player.priceProgress
  if (!progress) return Make.stat({ label, value: "none due" })
  return Make.stat({ label, value: `${Py.fixed(Math.abs(progress), 0)}% to a ${progress > 0 ? "rise" : "fall"}` })
}

/** The price, what moved it this gameweek, and where FPL says it goes next. */
export const market = (player: Fpl.Player): ReadonlyArray<Stat> => {
  const change = player.priceChange
  const net = player.transfersIn - player.transfersOut
  return [
    Make.stat({ label: "Price", value: Fpl.asMillions(player.cost) }),
    Make.stat({
      label: "This GW",
      value: `${change > 0 ? "+" : ""}${Py.fixed(change / 10, 1)}m`,
      tone: change > 0 ? "good" : change < 0 ? "warning" : "neutral",
    }),
    priceMove(player),
    better("Net transfers", `${net < 0 ? "" : "+"}${Py.grouped(net)}`),
    Make.stat({ label: "Owned by", value: `${Py.fixed(player.selectedBy, 1)}%` }),
  ]
}

/** This season match by match, newest first; none before he has a match to show. */
export const gameLog = (player: Fpl.Player, games: ReadonlyArray<Fpl.PlayerGame>): StatTable | null => {
  if (games.length === 0) return null
  const measures = GAME_LOG_COLUMNS[player.position] ?? GAME_LOG_COLUMNS["MID"] ?? []
  const rows = [...games].reverse().map(
    (g): StatRow =>
      Details.statRow({
        label: `GW${g.event} ${g.home ? "vs" : "at"} ${g.opponent}`,
        values: [String(g.points), String(g.minutes), ...measures.map(([, read]) => String(read(g)))],
        tone: g.points >= HAUL ? "good" : g.minutes > 0 && g.points <= BLANK_RETURN ? "warning" : "neutral",
      }),
  )
  return Details.statTable({ title: "Game log", tab: GAME_LOG_TAB, columns: ["Pts", "Min", ...measures.map(([label]) => label)], rows })
}

/** His club's next gameweeks: who, where, and how hard; none once the season has no gameweeks left, or where the list will not load. */
const fixturesTable = (player: Fpl.Player, weeks: ReadonlyArray<number>, clubs: ReadonlyMap<string, Fpl.Club>) =>
  Effect.gen(function* () {
    if (weeks.length === 0) return null
    const client = yield* FplClient
    const season = yield* client.seasonFixtures.pipe(
      Effect.map((fixtures): ReadonlyArray<Fpl.Fixture> | null => fixtures),
      Effect.catch(warnWithout(`Continuing without ${player.name}'s fixtures`, null)),
    )
    if (season === null) return null
    const named = inFull(clubs)
    const rows: Array<StatRow> = []
    for (const week of Outlook.runOf(player.team, weeks, Outlook.ticker(season))) {
      if (week.games.length === 0) {
        rows.push(Details.statRow({ label: `GW${week.week}`, values: ["no fixture", Details.NOT_APPLICABLE], tone: "warning" }))
      }
      for (const game of week.games) {
        rows.push(
          Details.statRow({
            label: `GW${week.week}${week.games.length > 1 ? " (double)" : ""}`,
            values: [`${game.home ? "vs" : "at"} ${named(game.opponent)}`, String(game.difficulty)],
            tone: game.difficulty >= HARD_FIXTURE ? "warning" : game.difficulty <= EASY_FIXTURE ? "good" : "neutral",
          }),
        )
      }
    }
    return Details.statTable({ title: "Fixtures", tab: FIXTURES_TAB, columns: ["Opponent", "FDR"], rows })
  })

const pyInt = (text: string): number | null => (/^\s*[+-]?\d+\s*$/.test(text) ? Number(text) : null)

/** This season's name, derived from the most recent finished one: '2026/27' after '2025/26'. */
export const seasonLabel = (past: ReadonlyArray<Fpl.PastSeason>): string => {
  const first = past[0]
  if (first === undefined) return "This season"
  const parts = first.season.split("/")
  const [start, end] = parts.map(pyInt)
  if (parts.length !== 2 || start === null || start === undefined || end === null || end === undefined) return "This season"
  return `${start + 1}/${String(end + 1).padStart(2, "0")}`
}

/** This season beside the two before it, read across rather than down. */
export const seasonTable = (player: Fpl.Player, past: ReadonlyArray<Fpl.PastSeason>, started: boolean): StatTable => {
  const seasons = past.slice(-PAST_SEASON_LIMIT).reverse()
  const columns = [seasonLabel(seasons), ...seasons.map((s) => s.season)]
  const row = (label: string, current: string, ofPast: (s: Fpl.PastSeason) => string, more: "higher" | "lower" | null = "higher") =>
    Details.statRow({ label, values: [started ? current : Details.NOT_APPLICABLE, ...seasons.map(ofPast)], better: more })
  const outfield = player.position !== "GKP"
  const keeperOrDefender = player.position === "GKP" || player.position === "DEF"
  const rows: Array<StatRow> = [
    row("Points", String(player.totalPoints), (s) => String(s.totalPoints)),
    row("Per start", Py.fixed(player.pointsPerGame, 1), (s) => Py.fixed(Fpl.pastPointsPerGame(s), 1)),
    row("Starts", String(player.starts), (s) => String(s.starts)),
    row("Minutes", Py.grouped(player.minutes), (s) => Py.grouped(s.minutes)),
    ...(outfield
      ? [row("Goals", String(player.goals), (s) => String(s.goals)), row("Assists", String(player.assists), (s) => String(s.assists))]
      : []),
    ...(keeperOrDefender
      ? [
          row("Clean sheets", String(player.cleanSheets), (s) => String(s.cleanSheets)),
          row("Conceded", String(player.goalsConceded), (s) => String(s.goalsConceded), "lower"),
        ]
      : []),
    ...(outfield ? [] : [row("Saves", String(player.saves), (s) => String(s.saves))]),
    ...(outfield ? [row("Def. contribution", String(player.defensiveContribution), (s) => String(s.defensiveContribution))] : []),
    row("Bonus", String(player.bonus), (s) => String(s.bonus)),
    ...(outfield
      ? [
          row("xG", Py.fixed(player.expectedGoals, 2), (s) => Py.fixed(s.expectedGoals, 2)),
          row("xA", Py.fixed(player.expectedAssists, 2), (s) => Py.fixed(s.expectedAssists, 2)),
        ]
      : []),
    // The market's own verdict on a season: what the price did over it.
    Details.statRow({
      label: "Price",
      values: [Fpl.asMillions(player.cost), ...seasons.map((s) => `${Fpl.asMillions(s.startCost)} → ${Fpl.asMillions(s.endCost)}`)],
    }),
  ]
  return Details.statTable({ title: "By season", tab: SEASONS_TAB, columns, rows })
}

/** Whose set-piece duty it is: only those he is on, or 'none'. */
export const setPieces = (player: Fpl.Player): ReadonlyArray<Stat> => {
  const duties: ReadonlyArray<readonly [string, number | null]> = [
    ["Penalties", player.penaltiesOrder],
    ["Corners", player.cornersOrder],
    ["Free kicks", player.freekicksOrder],
  ]
  const taken = duties.flatMap(([name, order]) =>
    order === null ? [] : [Make.stat({ label: name, value: `#${order}`, tone: order === 1 ? "good" : "neutral", better: "lower" })],
  )
  return taken.length > 0 ? taken : [Make.stat({ label: "Set pieces", value: "none" })]
}

/** A player warns whenever the game has flagged him at all. */
const toneOf = (player: Fpl.Player): Tone => (Fpl.availability(player) ? "warning" : "neutral")

/**
 * One player over four tabs: the week first (fixture, xP, form, his injury
 * where flagged), the underlying numbers, set pieces and the market; then his
 * season match by match, the gameweeks ahead, and the seasons before. His
 * header sets FPL's xP record on him beside the figure, from each gameweek's
 * `kept` as it stood at the deadline.
 */
export const detail = Effect.fn("PremierLeague.drawer")(function* (
  player: Fpl.Player,
  kept: ProjectionLog,
  dependences: ReadonlyArray<RoleDependence> = [],
) {
  const client = yield* FplClient
  const upcoming = yield* client.upcomingGameweek
  const gameweeks = yield* client.gameweeks
  const clubs = yield* clubsOf
  const club = clubs.get(player.team)
  const games = yield* summary(player)
  const hurt = News.group(player, gameweeks)
  const opponents = fixturesByClub(yield* client.fixtures(upcoming.id), [player.team]).get(player.team) ?? []
  const fixtureLine = fixtureText(opponents, inFull(yield* clubsOf))
  const week: Array<Stat> = [
    Make.stat({ label: "Fixture", value: fixtureLine }),
    better("Expected", `${Py.fixed(player.expectedPoints, 1)} xPts`),
    better("Form", Py.fixed(player.form, 1)),
  ]
  if (hurt === null) week.push(Make.stat({ label: "Availability", value: "fit", tone: "good" }))
  const last = gameweeks.reduce((most, g) => Math.max(most, g.id), gameweeks.length > 0 ? -Infinity : upcoming.id)
  const started = gameweeks.some((g) => g.finished)
  const tables = [
    gameLog(player, games.games),
    yield* fixturesTable(player, Outlook.weeksFrom(upcoming.id, last), clubs),
    seasonTable(player, games.past, started),
  ]
  const pairs = yield* Pregame.pairs(kept, gameweeks, player.id, games.games)
  return Details.playerDetail({
    player_id: String(player.id),
    name: player.fullName || player.name,
    position: player.position,
    team: player.team,
    team_name: club?.name ?? player.team,
    team_logo_url: club !== undefined && club.code ? badgeUrl(club.code) : "",
    headline: Py.fixed(player.expectedPoints, 1),
    headline_label: `xPts for ${upcoming.name}`,
    note: player.news,
    note_date: player.news && player.newsAdded !== null ? Dates.dayMonth(Dates.utcDay(player.newsAdded)) : "",
    expected_return: News.expectedReturn(player),
    dependences: [...dependences],
    track_record: [...records(Pregame.SOURCE, pairs)],
    image_url: player.code ? portraitUrl(player.code) : "",
    tone: toneOf(player),
    tabs: [WEEK_TAB, GAME_LOG_TAB, FIXTURES_TAB, SEASONS_TAB],
    groups: [
      Make.statGroup({ title: "This week", stats: week }),
      ...(hurt === null ? [] : [hurt]),
      Make.statGroup({ title: "Underlying", stats: [...underlying(player, games.games)] }),
      ...(player.position !== "GKP" ? [Make.statGroup({ title: "Set pieces", stats: [...setPieces(player)] })] : []),
      Make.statGroup({ title: "Market", stats: [...market(player)] }),
    ],
    tables: tables.filter((table): table is StatTable => table !== null),
  }) satisfies PlayerDetail
})
