import { type FixtureRun, type Match, Make, Py, Shapes, type PlayerRef } from "@fo/domain"
import { Fpl, FplClient, Timestamps } from "@fo/platforms"
import { DateTime, Effect } from "effect"
import { atTime } from "../shared/Dates"
import { ordinal } from "../shared/Places"
import { type Roster, starters } from "./Rules"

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
