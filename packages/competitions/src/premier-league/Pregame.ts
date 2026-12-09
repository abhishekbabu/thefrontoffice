import type { ProjectionLog } from "@fo/domain"
import type { Fpl } from "@fo/platforms"
import { DateTime, Effect, Option } from "effect"

/**
 * Each player's xP for each gameweek as it stood at the deadline
 * (`premier_league/pregame.py`). FPL publishes its projection only for the
 * gameweek ahead, with no history, so whenever the players are read before a
 * deadline each one's `ep_next` is kept as the gameweek's, the last read
 * before the deadline replacing earlier ones.
 */

/** Whose projections are kept: what his drawer names the record by. */
export const SOURCE = "FPL xP"

/** The season the gameweeks make up, by the year its first deadline falls in: '2026' for 2026/27. */
export const seasonOf = (gameweeks: ReadonlyArray<Fpl.Gameweek>): string =>
  gameweeks.length === 0
    ? ""
    : String(DateTime.toPartsUtc(gameweeks.reduce((first, g) => (DateTime.isLessThan(g.deadline, first.deadline) ? g : first)).deadline).year)

/**
 * Keep each player's `ep_next` as the xP of the gameweek whose deadline is
 * next, over what an earlier read kept; a player projected nothing is not
 * kept, nothing with no deadline ahead, and nothing where no figure moved.
 * Keeping is best effort: a page reads either way.
 */
export const record = Effect.fn("PremierLeague.pregame")(function* (
  log: ProjectionLog,
  gameweeks: ReadonlyArray<Fpl.Gameweek>,
  players: Iterable<Fpl.Player>,
) {
  const now = yield* DateTime.now
  const ahead = gameweeks
    .filter((g) => DateTime.isGreaterThan(g.deadline, now))
    .reduce<Fpl.Gameweek | undefined>((soonest, g) => (soonest === undefined || DateTime.isLessThan(g.deadline, soonest.deadline) ? g : soonest), undefined)
  if (ahead === undefined) return
  const season = seasonOf(gameweeks)
  const kept = Option.getOrElse(yield* log.week(season, ahead.id), () => ({}) as Readonly<Record<string, number>>)
  const fresh: Record<string, number> = {}
  for (const player of players) if (player.expectedPoints > 0) fresh[String(player.id)] = player.expectedPoints
  if (Object.entries(fresh).some(([pid, xp]) => kept[pid] !== xp)) {
    yield* log.keep(season, ahead.id, { ...kept, ...fresh }).pipe(
      Effect.catch((error) => Effect.logDebug(`Not keeping gameweek ${ahead.id}'s xP: ${error.detail}`)),
    )
  }
})

/**
 * Each finished gameweek he played, oldest first, as the gameweek, his points
 * and the xP kept for it: a double gameweek's two matches summed, as its xP
 * counts both; one none was kept for is left out.
 */
export const weekly = Effect.fn("PremierLeague.pregameWeekly")(function* (
  log: ProjectionLog,
  gameweeks: ReadonlyArray<Fpl.Gameweek>,
  playerId: number,
  games: ReadonlyArray<Fpl.PlayerGame>,
) {
  const season = seasonOf(gameweeks)
  const finished = gameweeks.filter((g) => g.finished).map((g) => g.id).sort((a, b) => a - b)
  const found: Array<readonly [number, number, number]> = []
  for (const event of finished) {
    const played = games.filter((game) => game.event === event).map((game) => game.points)
    const kept = yield* log.week(season, event)
    const projected = Option.isSome(kept) ? kept.value[String(playerId)] : undefined
    if (played.length > 0 && projected !== undefined) found.push([event, played.reduce((a, b) => a + b, 0), projected])
  }
  return found as ReadonlyArray<readonly [number, number, number]>
})

/** Each finished gameweek he played as his points beside the xP kept for it (`weekly`). */
export const pairs = (log: ProjectionLog, gameweeks: ReadonlyArray<Fpl.Gameweek>, playerId: number, games: ReadonlyArray<Fpl.PlayerGame>) =>
  Effect.map(weekly(log, gameweeks, playerId, games), (found) => found.map(([, scored, projected]) => [scored, projected] as const))
