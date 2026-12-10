import { type Opportunity, Py, type RoleDependence, Trend, type UsageTrend } from "@fo/domain"
import { Fpl, type FplFailure, FplClient } from "@fo/platforms"
import { Effect } from "effect"
import * as Shared from "../shared/Trends"
import * as Teammates from "./Teammates"

/**
 * FPL's usage trends (`premier_league/trends.py`): minutes a match and xGI
 * per 90 over the last four gameweeks, beside the season, for the whole game
 * at once off each finished gameweek's live feed. Whoever is not in your
 * squad is on the market.
 */

/** Gameweeks the recent figures cover. */
export const RECENT_WEEKS = 4
/** Gameweeks a row's sparkline draws, the recent ones last. */
export const RUN = 8
export const RECENT = `last ${RECENT_WEEKS} GWs`
export const SEASON = "season"
export const MINUTES_STEP = 15
export const XGI_STEP = 0.1
export const MINUTES_LEAST = 60
export const XGI_LEAST = 0.25
/** Fewest minutes an xGI per 90 is read over. */
export const PER_90_FLOOR = 90
/** Positions whose xGI is a role. */
export const OUTFIELD: ReadonlySet<string> = new Set(["DEF", "MID", "FWD"])

/** His minutes a match and, outfield, his xGI per 90: `recent` beside his season, `lines` for the sparkline. */
export const measures = (
  player: Fpl.Player,
  lines: ReadonlyArray<Fpl.LiveStat>,
  recent: ReadonlyArray<Fpl.LiveStat>,
  played: number,
): ReadonlyArray<Opportunity> => {
  const minutes = recent.reduce((total, line) => total + line.minutes, 0)
  const matches = recent.reduce((total, line) => total + line.matches, 0)
  const found = [
    Trend.opportunity("Min", minutes / matches, player.minutes / played, {
      step: MINUTES_STEP,
      least: MINUTES_LEAST,
      run: lines.filter((line) => line.matches).map((line) => line.minutes / line.matches),
    }),
  ]
  if (OUTFIELD.has(player.position) && minutes >= PER_90_FLOOR && player.minutes >= PER_90_FLOOR) {
    found.push(
      Trend.opportunity(
        "xGI/90",
        (90 * Py.sum(recent.map((line) => line.involvements))) / minutes,
        (90 * player.expectedGoalInvolvements) / player.minutes,
        {
          step: XGI_STEP,
          least: XGI_LEAST,
          run: lines.filter((line) => line.matches).map((line) => (line.minutes ? (90 * line.involvements) / line.minutes : 0)),
        },
      ),
    )
  }
  return found
}

/**
 * His trend over `weeks` (oldest first), where his club played in
 * `RECENT_WEEKS` of them and he was on for some; `played` is his club's
 * matches this season.
 */
export const read = (
  player: Fpl.Player,
  weeks: ReadonlyArray<ReadonlyMap<number, Fpl.LiveStat>>,
  played: number,
  mine: boolean,
): UsageTrend | null => {
  const lines = weeks.map((week) => week.get(player.id) ?? Fpl.liveStat({ points: 0, minutes: 0 }))
  const recent = lines.slice(-RECENT_WEEKS).filter((line) => line.matches)
  if (recent.length === 0 || !recent.some((line) => line.minutes) || !played) return null
  return Trend.trend({
    player_id: String(player.id),
    name: player.name,
    position: player.position,
    team: player.team,
    status: player.status === "a" ? "" : player.status.toUpperCase(),
    held: mine ? "mine" : "free",
    games: recent.length,
    measures: measures(player, lines, recent, played),
    starts: lines.filter((line) => line.matches).map((line) => line.starts > 0),
  })
}

/**
 * Each club's matches played this season: a double twice, a blank not at
 * all; the finished gameweeks for every club where the fixtures will not load.
 */
const matchesPlayed = (finished: number) =>
  Effect.flatMap(FplClient, (client) => client.seasonFixtures).pipe(
    Effect.map((fixtures) => {
      const played = new Map<string, number>()
      for (const f of fixtures.filter((f) => f.finished)) for (const club of [f.home, f.away]) played.set(club, (played.get(club) ?? 0) + 1)
      return (club: string) => played.get(club) ?? 0
    }),
    Effect.catch((error: FplFailure) =>
      Effect.as(
        Effect.logWarning(`Reading season minutes a gameweek, the season's fixtures would not load: ${error.detail}`),
        () => finished,
      ),
    ),
  )

/** Your squad's trends and the biggest rising roles in the market, over the finished gameweeks. */
export const board = Effect.fn("PremierLeague.trends")(function* (squad: ReadonlySet<number>) {
  const client = yield* FplClient
  const finished = (yield* client.gameweeks).filter((g) => g.finished).map((g) => g.id)
  const window = finished.slice(-RUN)
  const results = window.length > 0 ? yield* client.results(window) : new Map<number, ReadonlyMap<number, Fpl.LiveStat>>()
  const weeks = window.map((week) => results.get(week) ?? new Map<number, Fpl.LiveStat>())
  const played = yield* matchesPlayed(finished.length)
  const catalog = yield* client.players
  const found = [...catalog.values()].flatMap((player) => {
    const row = read(player, weeks, played(player.team), squad.has(player.id))
    return row === null ? [] : [row]
  })
  /** The rising rows' teammate splits, read in one batch for them alone. */
  const reasons = (rows: ReadonlyArray<UsageTrend>) =>
    Effect.gen(function* () {
      const shown = rows.flatMap((t) => {
        const player = catalog.get(Number(t.player_id))
        return player === undefined ? [] : [player]
      })
      if (shown.length === 0) return new Map<string, RoleDependence>()
      const roles = yield* Teammates.read(shown)
      return new Map(
        shown.flatMap((p) => {
          const role = Shared.boosted(roles.dependences(p))
          return role === null ? [] : [[String(p.id), role] as const]
        }),
      )
    })
  return yield* Shared.board(found, { recent: RECENT, season: SEASON, reasons })
})
