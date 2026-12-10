import {
  type ActivityMove,
  type ActivityRow,
  type FixtureRun,
  Make,
  type Match,
  type MoveLog,
  type PlayerRef,
  Py,
  type ScheduleRow,
  Shapes,
  type StandingRow,
  type Stat,
} from "@fo/domain"
import { Fpl, FplClient, type FplFailure, Timestamps } from "@fo/platforms"
import { DateTime, Effect } from "effect"
import { atTime } from "../shared/Dates"
import { ordinal } from "../shared/Places"
import { type Roster, starters, TRANSFER_CHIPS } from "./Rules"

/** The league beyond the gameweek: which mini-league an id names, and how a place in it reads (`premier_league/league.py`). */

/**
 * The mini-league behind an id, or null where it names none of this entry's:
 * the overall standing a manager with no private league is offered is no
 * league with a table.
 */
export const leagueOf = (entry: Fpl.Entry, leagueId: string): Fpl.MiniLeague | null =>
  entry.leagues.find((league) => String(league.id) === leagueId) ?? null

/** A mini-league position in its own format's terms: '3 of 12', '1st · head-to-head'. */
export const standing = (league: Fpl.MiniLeague): string => {
  if (league.isH2h) return `${ordinal(league.rank)} · head-to-head`
  if (league.rankCount) return `${Py.grouped(league.rank)} of ${Py.grouped(league.rankCount)}`
  return Py.grouped(league.rank)
}

/** FPL's own scale runs 1-5; 4 is where its UI starts calling a run hard. */
export const HARD_FIXTURE = 4

/** A tie's score, yours first, once its gameweek has been played; null before that, or with no tie. */
export const tieScore = (tie: Fpl.H2HMatch | null, played: boolean): readonly [number, number] | null =>
  tie !== null && played ? [tie.myPoints, tie.opponentPoints] : null

/** A squad's players at either club, starters first, in the order they were picked. */
const inMatch = (squad: Roster | null, clubs: readonly [string, string]): Array<PlayerRef> =>
  squad === null
    ? []
    : squad.picked
        .filter(([, player]) => clubs.includes(player.team))
        .map(([pick, player]) =>
          Make.playerRef({
            player_id: String(player.id),
            name: player.name,
            detail: `${player.position} · ${player.team}${Fpl.isStarting(pick) ? "" : " · bench"}`,
          }),
        )

/**
 * The real matches a gameweek is made of: both difficulties, the score once
 * each kicks off, and whose players are in it, those with no kickoff last.
 */
export const matches = Effect.fn("PremierLeague.matches")(function* (
  gameweek: number,
  mine: Roster | null = null,
  theirs: Roster | null = null,
) {
  const fixtures = yield* (yield* FplClient).fixtures(gameweek)
  const ordered = Py.sorted(fixtures, (f) => [f.kickoff === null, f.kickoff === null ? 0 : DateTime.toEpochMillis(f.kickoff)])
  return ordered.map(
    (f): Match =>
      Shapes.match({
        label: f.kickoff !== null ? atTime(f.kickoff) : "TBC",
        home: f.home,
        away: f.away,
        detail: `FDR ${f.homeDifficulty} / ${f.awayDifficulty}`,
        tone: Math.max(f.homeDifficulty, f.awayDifficulty) >= HARD_FIXTURE ? "warning" : "neutral",
        home_score: f.started ? f.homeScore : null,
        away_score: f.started ? f.awayScore : null,
        kickoff: f.kickoff === null ? null : Timestamps.formatWire(f.kickoff),
        yours: inMatch(mine, [f.home, f.away]),
        theirs: inMatch(theirs, [f.home, f.away]),
      }),
  )
})

/** A run's place in the lineup: a blank first, then by its matches' mean difficulty, hardest first. */
const hardest = (run: FixtureRun) => {
  const games = run.weeks[0]?.games ?? []
  return games.length === 0 ? -6 : -games.reduce((total, g) => total + g.difficulty, 0) / games.length
}

/** Your starters' matches in a gameweek, hardest first; a starter with no match is a blank, and leads. */
export const lineup = Effect.fn("PremierLeague.lineup")(function* (gameweek: number, squad: Roster | null) {
  if (squad === null) return []
  const fixtures = yield* (yield* FplClient).fixtures(gameweek)
  const runs = starters(squad).map((player) => {
    const games = fixtures.flatMap((f) => {
      const o = Fpl.opponentOf(f, player.team)
      return o === null ? [] : [{ opponent: o.club, home: o.home, difficulty: o.difficulty }]
    })
    return Shapes.fixtureRun({
      player_id: String(player.id),
      player: player.name,
      detail: `${player.position} · ${player.team}`,
      weeks: [{ week: gameweek, games }],
      flags: games.length > 0 ? [] : [`blank GW${gameweek}`],
    })
  })
  return Py.sorted(runs, hardest)
})

/** The clubs with no match in a gameweek's `games`, alphabetical; none where it lists no matches at all. */
export const blanks = Effect.fn("PremierLeague.blanks")(function* (games: ReadonlyArray<Match>) {
  if (games.length === 0) return []
  const playing = new Set(games.flatMap((m) => [m.home, m.away]))
  return Py.sorted([...(yield* (yield* FplClient).clubs).keys()].filter((club) => !playing.has(club)), (club) => club)
})

// ── the season, the table, the league's transfers ─────────────────────

/** How many gameweeks back the activity reaches: "what did I miss", not the season's every move. */
export const ACTIVITY_GAMEWEEKS = 3

/** Your tie in each gameweek in a head-to-head league; none in a classic one, or where FPL will not give them. */
const ties = Effect.fn("PremierLeague.ties")(function* (league: Fpl.MiniLeague, entryId: number) {
  if (!league.isH2h) return new Map<number, Fpl.H2HMatch>() as ReadonlyMap<number, Fpl.H2HMatch>
  return yield* (yield* FplClient).h2hSeason(league.id, entryId).pipe(
    Effect.catch((error: FplFailure) =>
      Effect.as(Effect.logWarning(`Continuing without the h2h season: ${error.detail}`), new Map<number, Fpl.H2HMatch>() as ReadonlyMap<number, Fpl.H2HMatch>),
    ),
  )
})

/** Your gameweeks, with the tie in each where the league has one, a result once FPL calls it finished. */
const seasonRows = Effect.fn("PremierLeague.seasonRows")(function* (
  league: Fpl.MiniLeague,
  playing: number,
  found: ReadonlyMap<number, Fpl.H2HMatch>,
) {
  const gameweeks = yield* (yield* FplClient).gameweeks
  return gameweeks.map((gw): ScheduleRow => {
    const tie = found.get(gw.id) ?? null
    const score = tieScore(tie, gw.finished)
    return Shapes.scheduleRow({
      label: gw.name,
      week: gw.id,
      date: atTime(gw.deadline),
      opponent: tie === null ? "" : tie.opponentName,
      detail: tie !== null ? "" : league.isH2h ? "no tie" : "",
      result: score === null ? "" : `${score[0]}-${score[1]}`,
      outcome: score === null ? null : Shapes.outcome(score[0], score[1]),
      is_current: gw.id === playing,
    })
  })
})

/** The table: in h2h on league points with the FPL total beside, in a classic league the total alone. */
const standings = (table: ReadonlyArray<Fpl.TableRow>, league: Fpl.MiniLeague, entryId: number): Array<StandingRow> =>
  table.map((row) =>
    Shapes.standingRow({
      rank: row.rank,
      name: row.entryName,
      detail: row.manager,
      record: Fpl.record(row),
      points: league.isH2h ? `${row.total} (${Py.grouped(row.pointsFor)} pts)` : Py.grouped(row.total),
      team_id: String(row.entry),
      is_mine: row.entry === entryId,
    }),
  )

/** One player a transfer moved; one the catalog no longer lists keeps his id. */
const moved = (
  element: number,
  change: "added" | "dropped",
  catalog: ReadonlyMap<number, Fpl.Player>,
  member: Fpl.TableRow,
): ActivityMove => {
  const player = catalog.get(element)
  return {
    player_id: String(element),
    player: player === undefined ? String(element) : player.name,
    position: player?.position ?? "",
    team: player?.team ?? "",
    change,
    manager: member.entryName,
    team_id: String(member.entry),
  }
}

/** The latest of a set of transfers (the first of the latest): when the move was made. */
const latestOf = (moves: ReadonlyArray<Fpl.TransferMade>): Fpl.TransferMade =>
  moves.reduce((last, t) => (DateTime.isGreaterThan(t.time, last.time) ? t : last))

const latest = (moves: ReadonlyArray<Fpl.TransferMade>): DateTime.Utc => latestOf(moves).time

/** One manager's transfers for one deadline, each player in before each player out. */
const activityRow = (
  member: Fpl.TableRow,
  event: number,
  moves: ReadonlyArray<Fpl.TransferMade>,
  chip: string,
  catalog: ReadonlyMap<number, Fpl.Player>,
  isMine: boolean,
  isOpponent = false,
): ActivityRow => {
  const label = TRANSFER_CHIPS.has(chip) ? (Fpl.CHIP_NAMES[chip] ?? chip) : moves.length === 1 ? "1 transfer" : `${moves.length} transfers`
  const players = [
    ...moves.map((t) => moved(t.elementIn, "added", catalog, member)),
    ...moves.map((t) => moved(t.elementOut, "dropped", catalog, member)),
  ]
  const at = latest(moves)
  return Shapes.activityRow({
    when: atTime(at),
    who: member.entryName,
    what: `GW${event} · ${label}`,
    detail: players.map((m) => `${m.change === "added" ? "+" : "-"}${m.player}`).join(", "),
    is_mine: isMine,
    is_opponent: isOpponent,
    moves: players,
    at: latestOf(moves).at,
  })
}

/** Transfers by gameweek, in the order the gameweeks first appear. */
const byWeek = (transfers: ReadonlyArray<Fpl.TransferMade>) => {
  const weeks = new Map<number, Array<Fpl.TransferMade>>()
  for (const t of transfers) weeks.set(t.event, [...(weeks.get(t.event) ?? []), t])
  return weeks
}

/**
 * Every member's transfers over the last few gameweeks, newest first: one row
 * per manager per gameweek. A member whose transfers will not load is left out.
 */
export const activity = Effect.fn("PremierLeague.activity")(function* (
  table: ReadonlyArray<Fpl.TableRow>,
  entryId: number,
  playing: number,
  opponent: number | null = null,
) {
  const client = yield* FplClient
  const catalog = yield* client.players
  const first = playing - ACTIVITY_GAMEWEEKS + 1
  const dated: Array<readonly [DateTime.Utc, ActivityRow]> = []
  for (const member of table) {
    const read = yield* Effect.gen(function* () {
      const transfers = (yield* client.transfers(member.entry)).filter((t) => first <= t.event && t.event <= playing)
      const chips = transfers.length > 0 ? new Map((yield* client.chipsPlayed(member.entry)).map((c) => [c.event, c.name])) : new Map<number, string>()
      return { transfers, chips }
    }).pipe(
      Effect.catch((error: FplFailure) => Effect.as(Effect.logWarning(`Skipping ${member.entryName}'s transfers: ${error.detail}`), null)),
    )
    if (read === null) continue
    for (const [event, moves] of byWeek(read.transfers)) {
      const row = activityRow(member, event, moves, read.chips.get(event) ?? "", catalog, member.entry === entryId, member.entry === opponent)
      dated.push([latest(moves), row])
    }
  }
  return Py.sorted(dated, ([at]) => DateTime.toEpochMillis(at), true).map(([, row]) => row)
})

/**
 * Every member's transfers this season, a row per gameweek, for each
 * manager's profile; a Wildcard's or Free Hit's left out, as is a member
 * whose transfers will not load.
 */
export const seasonMoves = Effect.fn("PremierLeague.seasonMoves")(function* (league: Fpl.MiniLeague, entryId: number, playing: number) {
  const client = yield* FplClient
  const table = yield* client.standings(league.id, league.isH2h)
  const catalog = yield* client.players
  const rows: Array<readonly [number, ActivityRow]> = []
  for (const member of table) {
    const read = yield* Effect.gen(function* () {
      const transfers = (yield* client.transfers(member.entry)).filter((t) => t.event <= playing)
      const rebuilt = new Set((yield* client.chipsPlayed(member.entry)).filter((c) => TRANSFER_CHIPS.has(c.name)).map((c) => c.event))
      return transfers.filter((t) => !rebuilt.has(t.event))
    }).pipe(
      Effect.catch((error: FplFailure) =>
        Effect.as(Effect.logWarning(`Leaving ${member.entryName}'s transfers out of the move log: ${error.detail}`), null),
      ),
    )
    if (read === null) continue
    for (const [event, moves] of byWeek(read)) {
      rows.push([DateTime.toEpochMillis(latest(moves)), activityRow(member, event, moves, "", catalog, member.entry === entryId)])
    }
  }
  return {
    moves: Py.sorted(rows, ([at]) => at).map(([, row]) => row),
    weeks: Math.max(1, playing),
    teams: table.map((member) => Shapes.teamRef({ team_id: String(member.entry), name: member.entryName, is_mine: member.entry === entryId })),
  } satisfies MoveLog
})

/** How the season is going, in FPL's own currency: points, overall rank, and this mini-league (`prompt.season_headline`). */
export const seasonHeadline = (entry: Fpl.Entry, leagueId: string): Array<Stat> => {
  const league = leagueOf(entry, leagueId)
  return [
    Make.stat({ label: "Points", value: Py.grouped(entry.overallPoints) }),
    Make.stat({ label: "Overall rank", value: Py.grouped(entry.overallRank) }),
    ...(league === null ? [] : [Make.stat({ label: "Mini-league", value: standing(league) })]),
  ]
}

/**
 * The season, the table, the league's transfers, and the real matches behind
 * the gameweek; the matches alone where the id names no league with a table.
 */
export const build = Effect.fn("PremierLeague.build")(function* (
  league: Fpl.MiniLeague | null,
  entryId: number,
  playing: number,
  mine: Roster | null = null,
  theirs: Roster | null = null,
) {
  const games = yield* matches(playing, mine, theirs)
  if (league === null) return Shapes.leagueSchedule({ matches: games })
  const table = yield* (yield* FplClient).standings(league.id, league.isH2h)
  const found = yield* ties(league, entryId)
  const facing = found.get(playing)
  return Shapes.leagueSchedule({
    season: yield* seasonRows(league, playing, found),
    standings: standings(table, league, entryId),
    matches: games,
    activity: yield* activity(table, entryId, playing, facing === undefined ? null : facing.opponentEntry),
  })
})
