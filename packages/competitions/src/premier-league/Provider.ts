import {
  type CompetitionProvider,
  type Failure,
  type ForecastPort,
  type MovePlanPort,
  type OutcomePort,
  type ProjectionHistoryPort,
  type Played,
  type SeasonResultsPort,
  type FreshnessPort,
  type LeagueRef,
  Make,
  type MoveBudgetPort,
  type MoveLog,
  type MoveLogPort,
  type OutlookPort,
  type ScheduleGridPort,
  Shapes,
  type UsageTrendPort,
  type WeekBrowsingPort,
  type Order,
  type PlayerCard,
  type PlayerSearchPort,
  type PortName,
  type ProjectionLog,
  type Provider,
  Py,
  NotFoundError,
  type TeamRef,
} from "@fo/domain"
import { Fpl, FplClient, type FplFailure, Timestamps } from "@fo/platforms"
import { DateTime, Effect, Option } from "effect"
import { normalizeName } from "../shared/Names"
import * as Paging from "../shared/Paging"
import * as Scored from "../shared/Scored"
import { seed } from "../shared/Seeds"
import * as Drawer from "./Drawer"
import * as Forecast from "./Forecast"
import { blanks, build, leagueOf, lineup, matches, seasonHeadline, seasonMoves, standing } from "./League"
import * as Outlook from "./Outlook"
import * as Planner from "./Planner"
import * as Pregame from "./Pregame"
import * as Prompt from "./Prompt"
import * as Results from "./Results"
import * as Actions from "./Actions"
import { bestLineup, chipInPlay, chipsLeft, fixturesByClub, plays, players, purchasePrices, type Roster, sellingPrice, TRANSFER_HIT } from "./Rules"
import * as Teammates from "./Teammates"
import * as Views from "./Views"
import * as Grid from "./Grid"
import * as Trends from "./Trends"
import { allowance, browsed, focus, livePoints, numbered, over, picked, squadOf, summary as weekSummary, tie, tieRoster } from "./Week"
import * as Worth from "./Worth"

/**
 * Fantasy Premier League on the official game (`premier_league/fpl.py`): the
 * port. The only sport here whose league platform is also its stats
 * provider, so there is no second platform to join names against.
 *
 * Built for one request over that request's `FplClient`, as Python builds a
 * provider per request, so the bootstrap is read once a page.
 */

/** Where the moves are actually made. */
const leagueUrl = (league: Fpl.MiniLeague) =>
  `https://fantasy.premierleague.com/leagues/${league.id}/standings/${league.isH2h ? "h" : "c"}`

/** A manager's points page on FPL's own site. */
const entryUrl = (entryId: number, gameweek: number) => `https://fantasy.premierleague.com/entry/${entryId}/event/${gameweek}`

/** The ports `FPLProvider` implements whose engines the Python app still runs. */
export const ELSEWHERE: ReadonlySet<PortName> = new Set<PortName>([
  "LeagueRefreshProvider",
])

/** The ports answered here, each `Some` on every provider `make` builds. */
export const HERE = [
  "ForecastProvider",
  "SeasonResultsProvider",
  "ProjectionHistoryProvider",
  "MovePlanProvider",
  "FreshnessProvider",
  "PlayerSearchProvider",
  "MoveBudgetProvider",
  "OutlookProvider",
  "WeekBrowsingProvider",
  "ScheduleGridProvider",
  "UsageTrendProvider",
  "MoveLogProvider",
] as const satisfies ReadonlyArray<PortName>

/** Every optional port `FPLProvider` implements: what the picker's flags read. */
export const OFFERS: ReadonlySet<PortName> = new Set<PortName>([...HERE, ...ELSEWHERE])

/** Everybody who can play, best worth first: the transfer market as every view of it ranks it. */
export const market = (catalog: Iterable<Fpl.Player>, value: Worth.Valuation): ReadonlyArray<Fpl.Player> =>
  Py.sorted(
    [...catalog].filter(plays),
    (p) => [-value(p), -p.form, p.name],
  )

/** The provider for the FPL entry `entryId`, its xP kept in `pregame`. */
export const make = Effect.fn("PremierLeague.provider")(function* (
  entryId: number,
  pregame: ProjectionLog,
  /** Your players the manager marked untouchable in a league, by element id: never sold. */
  untouchable: (leagueId: string) => Effect.Effect<ReadonlyArray<string>> = () => Effect.succeed([]),
) {
  const client = yield* FplClient
  const run = <A>(effect: Effect.Effect<A, Failure, FplClient>): Effect.Effect<A, Failure> =>
    Effect.provideService(effect, FplClient, client)

  /** A manager's fifteen as last picked: the latest gameweek with published picks. */
  const squad = (entry: number) => Effect.flatMap(picked, (week) => squadOf(entry, week.id))

  /** Keep each player's xP for the gameweek whose deadline is next, as every read before it is the last so far. */
  const keepXp = Effect.gen(function* () {
    yield* Pregame.record(pregame, yield* client.gameweeks, (yield* client.players).values())
  })

  /** Every player's worth for the gameweek still open, each one's xP kept as it reads now. */
  const value = Effect.gen(function* () {
    yield* keepXp
    return yield* Worth.gather(yield* client.upcomingGameweek)
  })

  /** A manager's points page, at the latest gameweek with picks to show. */
  const pageOf = (entry: number) =>
    Effect.map(client.currentGameweek, (current) => entryUrl(entry, Option.match(current, { onNone: () => 1, onSome: (gw) => gw.id })))

  const listLeagues = Effect.gen(function* () {
    const entry = yield* client.entry(entryId)
    const own = entry.leagues.filter((league) => league.isPrivate)
    if (own.length === 0) {
      return [
        Make.leagueRef({
          league_id: String(entry.entryId),
          name: entry.name,
          detail: `overall rank ${Py.grouped(entry.overallRank)} · ${entry.overallPoints} pts`,
          url: yield* pageOf(entry.entryId),
        }),
      ] satisfies ReadonlyArray<LeagueRef>
    }
    return own.map((league) =>
      Make.leagueRef({ league_id: String(league.id), name: league.name, detail: `${standing(league)} · ${entry.name}`, url: leagueUrl(league) }),
    )
  })

  const teams = (leagueId: string) =>
    Effect.gen(function* () {
      const league = leagueOf(yield* client.entry(entryId), leagueId)
      if (league === null) return []
      const rows = yield* client.standings(league.id, league.isH2h)
      const refs: Array<TeamRef> = []
      for (const row of rows) {
        refs.push({ team_id: String(row.entry), name: row.entryName, detail: row.manager, url: yield* pageOf(row.entry), is_mine: row.entry === entryId })
      }
      return Py.sorted(refs, (ref) => [!ref.is_mine, ref.name.toLowerCase()])
    })

  const roster = (_leagueId: string) =>
    run(
      Effect.gen(function* () {
        const mine = yield* squad(entryId)
        const roles = yield* Teammates.read(players(mine))
        return Views.squadCards(mine, yield* value, roles.dependences)
      }),
    )

  const rosterOf = (_leagueId: string, teamId: string): Effect.Effect<ReadonlyArray<PlayerCard>, Failure> =>
    /^\d+$/.test(teamId)
      ? run(Effect.gen(function* () {
          const theirs = yield* squad(Number(teamId))
          return Views.squadCards(theirs, yield* value)
        }))
      : Effect.fail(new NotFoundError({ detail: `No team ${teamId} in this league.` }))

  const freeAgents = (_leagueId: string, query: Order.PlayerQuery) =>
    run(
      Effect.gen(function* () {
        yield* Paging.view(query, []) // no other lists: one asked for is refused, not ignored
        const mine = yield* client.squad(entryId, (yield* picked).id)
        const owned = new Set(mine.picks.map((pick) => pick.element))
        const worth = yield* value
        const catalog = yield* client.players
        const shown = market(catalog.values(), worth).filter((p) => !owned.has(p.id))
        // Each club's matches in the gameweek decided, blank or double; none where no fixture is published.
        const fixtures = worth.weeks.get((yield* client.upcomingGameweek).id) ?? []
        const counts =
          fixtures.length > 0
            ? new Map([...fixturesByClub(fixtures, new Set(shown.map((p) => p.team)))].map(([club, found]) => [club, found.length]))
            : undefined
        return Paging.page(shown.map((p) => Views.marketCard(p, worth, counts)), query)
      }),
    )

  const searchPlayers = (_leagueId: string, text: string) =>
    run(
      Effect.gen(function* () {
        const wanted = normalizeName(text)
        if (wanted.length < 2) return []
        const catalog = yield* client.players
        const found = [...catalog.values()].filter((p) => normalizeName(p.fullName).includes(wanted) || normalizeName(p.name).includes(wanted))
        const worth = yield* value
        return Py.sorted(found, (p) => [-worth(p), -p.selectedBy, -p.totalPoints])
          .slice(0, 10)
          .map((p) => Make.playerRef({ player_id: String(p.id), name: p.fullName || p.name, detail: `${p.position} · ${p.team} · ${Fpl.asMillions(p.cost)}` }))
      }),
    )

  /** Current: every page asks the platform, keeping a copy only as long as it holds. */
  const freshness = (_leagueId: string) =>
    Effect.map(DateTime.now, (now) => Make.freshness({ session: "live", as_of: Timestamps.formatWire(now) }))

  /** The chips issued and the ones spent; none of either where they will not load. */
  const chips = Effect.all([client.chips, client.chipsPlayed(entryId)]).pipe(
    Effect.catch((error) =>
      Effect.as(Effect.logWarning(`Continuing without the chips: ${error.detail}`), [[], []] as const),
    ),
  )

  /**
   * The free transfers banked for the next deadline and the points each one
   * past them costs (unlimited and free while a Wildcard or Free Hit is played
   * on it), then the chips still to play.
   */
  const moveBudget = (_leagueId: string) =>
    run(
      Effect.gen(function* () {
        const week = (yield* client.upcomingGameweek).id
        const [issued, played] = yield* chips
        const active = chipInPlay(played, week)
        const free = yield* allowance(entryId, week)
        const left = chipsLeft(issued, played, week).map((chip) => Fpl.chipLabel(chip.name))
        const transfers = Make.moveBudget({
          kind: "transfers",
          amount: free,
          hit: active === undefined ? TRANSFER_HIT : 0,
          chip: active === undefined ? null : Fpl.chipLabel(active.name),
        })
        return left.length > 0 ? [transfers, Make.moveBudget({ kind: "chips", amount: left.length, chips: left })] : [transfers]
      }),
    )

  /** One player's drawer, his xP kept as it reads now, with whose absence his points hang on. */
  const player = (_leagueId: string, playerId: string) =>
    run(
      Effect.gen(function* () {
        const catalog = yield* client.players
        const found = /^\d+$/.test(playerId) ? catalog.get(Number(playerId)) : undefined
        if (found === undefined) {
          return yield* new NotFoundError({ detail: `Not in the league: ${playerId}. Use the full name as the platform shows it.` })
        }
        yield* keepXp
        const roles = yield* Teammates.read([found])
        return yield* Drawer.detail(found, pregame, roles.dependences(found))
      }),
    )

  /**
   * A squad's next gameweeks as fixtures, yours where `teamId` is empty: from
   * the gameweek still open, none once the season has run out.
   */
  const weeksAhead = (_leagueId: string, teamId: string) =>
    teamId !== "" && !/^\d+$/.test(teamId)
      ? Effect.fail(new NotFoundError({ detail: `No team ${teamId} in this league.` }))
      : run(
          Effect.gen(function* () {
            const theirs = yield* squad(teamId === "" ? entryId : Number(teamId))
            const gameweeks = yield* client.gameweeks
            const upcoming = yield* client.upcomingGameweek
            const last = gameweeks.reduce((most, g) => Math.max(most, g.id), gameweeks.length > 0 ? -Infinity : upcoming.id)
            const weeks = gameweeks.every((g) => g.finished) ? [] : Outlook.weeksFrom(upcoming.id, last)
            return Outlook.outlook(theirs, yield* client.seasonFixtures, weeks)
          }),
        )

  /**
   * Your squad and your opponent's for a gameweek's matches; none for either
   * that will not load. Enrichment: before the season there are no picks.
   */
  const matchRosters = (leagueId: string, week: number) =>
    Effect.gen(function* () {
      const current = yield* client.currentGameweek
      if (Option.isNone(current)) return [null, null] as const
      const squadWeek = Math.min(week, current.value.id)
      const mine = yield* squadOf(entryId, squadWeek).pipe(
        Effect.catch((error: FplFailure) =>
          Effect.as(Effect.logWarning(`Continuing without your players in the matches: ${error.detail}`), null),
        ),
      )
      if (mine === null) return [null, null] as const
      return [mine, yield* tieRoster(yield* tie(leagueId, entryId, week), squadWeek)] as const
    })

  /** Any other gameweek, played or to come; each player's xP kept as it reads now. */
  const weekOf = (leagueId: string, week: number) =>
    run(Effect.flatMap(value, (worth) => browsed(entryId, leagueId, week, worth)))

  /** The real matches of any gameweek, its blanks, and the players each side has in it. */
  const gamesOf = (leagueId: string, week: number) =>
    run(
      Effect.gen(function* () {
        yield* numbered(week)
        const [mine, theirs] = yield* matchRosters(leagueId, week)
        const games = yield* matches(week, mine, theirs)
        return Shapes.slate({ games, byes: yield* blanks(games), lineup: yield* lineup(week, mine) })
      }),
    )

  /** The fixture ticker from `week` (the one in focus without one), with your squad's and your opponent's clubs. */
  const scheduleGrid = (leagueId: string, week?: number) =>
    run(
      Effect.gen(function* () {
        const first = week !== undefined ? (yield* numbered(week)).id : (yield* focus).id
        const gameweeks = (yield* client.gameweeks).filter((g) => g.id >= first).slice(0, Grid.AHEAD)
        const [mine, theirs] = yield* matchRosters(leagueId, first)
        const squads = [mine === null ? [] : players(mine), theirs === null ? [] : players(theirs)] as const
        return Grid.ticker(gameweeks, yield* client.seasonFixtures, (yield* client.clubs).keys(), squads)
      }),
    )

  /** Minutes a match and xGI per 90 over the last gameweeks beside the season: your squad's, and the market's rises. */
  const usageTrends = (_leagueId: string) =>
    run(
      Effect.gen(function* () {
        const mine = yield* squad(entryId)
        return yield* Trends.board(new Set(players(mine).map((p) => p.id)))
      }),
    )

  /** The season, the table, the league's transfers and the real matches, marked on the gameweek in focus. */
  const schedule = (leagueId: string) =>
    run(
      Effect.gen(function* () {
        const playing = yield* focus
        const [mine, theirs] = yield* matchRosters(leagueId, playing.id)
        const entry = yield* client.entry(entryId)
        const built = yield* build(leagueOf(entry, leagueId), entryId, playing.id, mine, theirs)
        // The season's figures head the league view, which is the question they answer.
        return { ...built, headline: seasonHeadline(yield* client.entry(entryId), leagueId) }
      }),
    )

  /** Every member's transfers this season, Wildcards and Free Hits left out; none in a league with no table. */
  const moveLog = (leagueId: string) =>
    run(
      Effect.gen(function* () {
        const found = leagueOf(yield* client.entry(entryId), leagueId)
        const playing = (yield* focus).id
        if (found === null) return { moves: [], weeks: Math.max(1, playing), teams: [] } satisfies MoveLog
        return yield* seasonMoves(found, entryId, playing)
      }),
    )

  /**
   * The gameweek in focus's head-to-head tie, ready to simulate: none in a
   * classic league, in a gameweek without a tie, and for `candidates`, since a
   * transfer is weighed over the weeks ahead rather than one tie.
   */
  const matchupInput = (leagueId: string, candidates: ReadonlyArray<string> = []) =>
    run(
      Effect.gen(function* () {
        if (candidates.length > 0) return Option.none()
        const found = leagueOf(yield* client.entry(entryId), leagueId)
        if (found === null || !found.isH2h) return Option.none()
        const gameweek = yield* focus
        const opponent = yield* tie(leagueId, entryId, gameweek.id)
        if (opponent === null) return Option.none()
        const latest = (yield* picked).id
        const squadWeek = Math.min(gameweek.id, latest)
        const mine = yield* squadOf(entryId, squadWeek)
        const theirs = yield* squadOf(opponent.opponentEntry, squadWeek)
        const toCome = gameweek.id > latest
        const logs = yield* client.playerSummaries(Forecast.everyone(mine, theirs))
        const both = [...players(mine), ...players(theirs)]
        const expected = new Map<number, number>()
        if (toCome) {
          const worth = yield* Worth.gather(gameweek)
          for (const p of both) {
            const his = worth.of(p)
            const each = his === undefined ? null : Worth.perMatch(his)
            if (each !== null) expected.set(p.id, each)
          }
        }
        const week: Forecast.Gameweek = {
          fixtures: fixturesByClub(yield* client.fixtures(gameweek.id), both.map((p) => p.team)),
          games: new Map([...logs.values].map(([pid, summary]) => [pid, summary.games] as const)),
          live: toCome ? new Map() : yield* livePoints(gameweek.id),
          recentFrom: Forecast.recentFrom(gameweek.id),
          toCome,
          expected,
          published: true,
        }
        return Option.some(Forecast.matchup(mine, theirs, week, seed(leagueId, entryId, gameweek.id)))
      }),
    )

  /**
   * What the game would pay for each of the squad, by element id: half of any
   * rise since purchase kept back. Current prices, the optimistic case, where
   * the transfer history will not load.
   */
  const sellingPrices = (mine: Roster) =>
    Effect.all([client.transfers(entryId), client.chipsPlayed(entryId)]).pipe(
      Effect.map(([made, played]) => {
        const bought = purchasePrices(players(mine), made, played)
        return new Map(players(mine).map((p) => [p.id, sellingPrice(bought.get(p.id)!, p.cost)] as const)) as ReadonlyMap<number, number>
      }),
      Effect.catch((error) => Effect.as(Effect.logWarning(`Pricing sales at current prices: ${error.detail}`), new Map<number, number>())),
    )

  /**
   * What the gameweek still open is decided on, and the best eleven for it,
   * never selling an untouchable: the squad last fielded, the worth, fixtures
   * and allowance for the gameweek whose deadline is next.
   */
  const plan = (leagueId: string) =>
    Effect.gen(function* () {
      const upcoming = yield* client.upcomingGameweek
      const mine = yield* squad(entryId)
      const worth = yield* Worth.gather(upcoming)
      const [issued, played] = yield* chips
      const found: Actions.Plan = {
        roster: mine,
        value: worth,
        upcoming,
        // Keyed to the next deadline, because that is the one an allowance can still be spent against.
        allowance: yield* allowance(entryId, upcoming.id),
        selling: yield* sellingPrices(mine),
        market: market((yield* client.players).values(), worth),
        chips: issued,
        played,
        untouchable: new Set(yield* untouchable(leagueId)),
      }
      return [found, bestLineup(players(mine), worth)] as const
    })

  /** The gameweek in focus: both squads, the fixtures, and what to do before the next deadline. */
  const summary = (leagueId: string) =>
    run(
      Effect.gen(function* () {
        const [found, best] = yield* plan(leagueId)
        return yield* weekSummary(entryId, leagueId, found.value, best, found.allowance, Actions.build(found, best))
      }),
    )

  /**
   * Every gameweek finished, each manager's points in it, and your eleven
   * against the best one; nothing for the overall standing, which is no league to compare within.
   */
  const seasonResults = (leagueId: string) =>
    run(
      Effect.gen(function* () {
        const found = leagueOf(yield* client.entry(entryId), leagueId)
        if (found === null) {
          return { mine: String(entryId), names: new Map(), weeks: [], categories: [], lineups: null, unit: "pts", median: false, missed: null } satisfies Played.SeasonResults
        }
        return yield* Results.seasonResults(entryId, found)
      }),
    )

  /**
   * Every gameweek over but the first, which has no matches before it to draw a
   * player from; none outside a head-to-head league, which has no tie to replay.
   */
  const playedWeeks = (leagueId: string) =>
    run(
      Effect.gen(function* () {
        const found = leagueOf(yield* client.entry(entryId), leagueId)
        const current = yield* client.currentGameweek
        if (found === null || !found.isH2h || Option.isNone(current)) return []
        const last = (yield* over(current.value)) ? current.value.id : current.value.id - 1
        return Array.from({ length: Math.max(0, last - 1) }, (_, i) => i + 2)
      }),
    )

  /** Your tie in `week`, rebuilt as it stood at its deadline, with how it ended; none where you had no tie. */
  const playedMatchups = (leagueId: string, week: number) =>
    run(
      Effect.gen(function* () {
        const found = yield* tie(leagueId, entryId, week)
        if (found === null) return []
        const mine = yield* squadOf(entryId, week)
        const theirs = yield* squadOf(found.opponentEntry, week)
        const logs = yield* client.playerSummaries(Forecast.everyone(mine, theirs), week)
        const games = new Map([...logs.values].map(([pid, summary]) => [pid, summary.games] as const))
        const matchup = Forecast.played(mine, theirs, yield* client.fixtures(week), games, week, seed(leagueId, entryId, week))
        return [{ week, matchup, mine: found.myPoints, theirs: found.opponentPoints, categories: {}, yours: true }]
      }),
    )

  /** Your squad's finished gameweeks beside the xP kept for each, from the match logs read for the squad. */
  const projectedGames = (_leagueId: string) =>
    run(
      Effect.gen(function* () {
        const mine = players(yield* squad(entryId))
        const gameweeks = yield* client.gameweeks
        const finished = gameweeks.filter((g) => g.finished).map((g) => g.id)
        if (finished.length === 0 || mine.length === 0) return [Pregame.SOURCE, []] as const
        const logs = (yield* client.playerSummaries(mine.map((p) => p.id), Math.max(...finished))).values
        const games: Array<Played.ProjectedGame> = []
        for (const p of mine) {
          const log = logs.get(p.id)
          if (log === undefined) continue
          for (const [week, scored, projected] of yield* Pregame.weekly(pregame, gameweeks, p.id, log.games)) {
            games.push({ player_id: String(p.id), player: p.name, position: p.position, week, projected, scored })
          }
        }
        return [Pregame.SOURCE, games] as const
      }),
    )

  /** Each player's FPL points in every gameweek from `week` on that he played in, the one under way included. */
  const scoredSince = (_leagueId: string, playerIds: ReadonlyArray<string>, week: number) =>
    run(
      Effect.gen(function* () {
        const gameweeks = yield* client.gameweeks
        const done = gameweeks.filter((g) => g.finished && g.id >= week).map((g) => g.id)
        const results = new Map(done.length > 0 ? yield* client.results(done) : [])
        const underWay = gameweeks.find((g) => g.isCurrent && !g.finished && g.id >= week)
        if (underWay !== undefined) results.set(underWay.id, yield* client.live(underWay.id))
        const played = new Map(
          playerIds
            .filter((pid) => /^\d+$/.test(pid))
            .map((pid) => [
              pid,
              [...results].flatMap(([gw, stats]) => {
                const stat = stats.get(Number(pid))
                return stat !== undefined && Fpl.hasPlayed(stat) ? [[gw, stat.points] as const] : []
              }),
            ]),
        )
        return Scored.since(played, week, "gameweek")
      }),
    )

  /**
   * The gameweeks of the horizon, the to-do list's transfers with what each adds in every one of them, the
   * free transfers and the chips left, for the planner; no gameweeks once the season is over.
   */
  const planInputs = (leagueId: string) =>
    run(
      Effect.gen(function* () {
        const [found] = yield* plan(leagueId)
        const over = (yield* client.gameweeks).every((g) => g.finished)
        return Planner.inputs(found, yield* moveBudget(leagueId), over)
      }),
    )

  /** The gameweek and its to-do list, rendered as the text a model reads. */
  const buildContext = (leagueId: string) =>
    run(
      Effect.gen(function* () {
        const [found, best] = yield* plan(leagueId)
        return Prompt.build({
          leagueId,
          entry: yield* client.entry(entryId),
          upcoming: found.upcoming,
          roster: found.roster,
          market: found.market,
          value: found.value,
          best,
          allowance: found.allowance,
          fixtures: fixturesByClub(found.value.weeks.get(found.upcoming.id) ?? [], players(found.roster).map((p) => p.team)),
          selling: found.selling,
          tasks: Actions.build(found, best),
          untouchable: found.untouchable,
        })
      }),
    )

  const core: CompetitionProvider = { rosterMove: "transfer", summary, listLeagues, teams, roster, rosterOf, freeAgents, player, schedule, buildContext }
  const ports = {
    ForecastProvider: Option.some<ForecastPort>({ matchupInput, playedWeeks, playedMatchups }),
    OutcomeProvider: Option.some<OutcomePort>({ scoredSince }),
    SeasonResultsProvider: Option.some<SeasonResultsPort>({ seasonResults }),
    ProjectionHistoryProvider: Option.some<ProjectionHistoryPort>({ projectedGames }),
    MovePlanProvider: Option.some<MovePlanPort>({ planInputs }),
    FreshnessProvider: Option.some<FreshnessPort>({ freshness }),
    PlayerSearchProvider: Option.some<PlayerSearchPort>({ searchPlayers }),
    OutlookProvider: Option.some<OutlookPort>({ weeksAhead }),
    MoveBudgetProvider: Option.some<MoveBudgetPort>({ moveBudget }),
    WeekBrowsingProvider: Option.some<WeekBrowsingPort>({ weekOf, gamesOf }),
    ScheduleGridProvider: Option.some<ScheduleGridPort>({ scheduleGrid }),
    UsageTrendProvider: Option.some<UsageTrendPort>({ usageTrends }),
    MoveLogProvider: Option.some<MoveLogPort>({ moveLog }),
  }
  // The market is not priced: a transfer is weighed over the weeks ahead rather than one tie.
  return { core, ports, elsewhere: ELSEWHERE, pricesPickups: false } satisfies Provider
})
