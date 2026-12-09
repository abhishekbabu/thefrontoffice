import { Details, Py, type ProjectionRecord } from "@fo/domain"

/**
 * How a projection source has fared on one player (`competitions/accuracy.py`):
 * the last few games it projected, what he scored beside each, read into the
 * record his drawer lists.
 */

/** The games a record is read over: his last six projected. */
export const RECENT_GAMES = 6

/**
 * How far a source's projections landed from `games` (each what he scored and
 * what it projected), on average, and which way: scored over projected less
 * one (`miss_and_lean`); `games` is never empty.
 */
export const missAndLean = (games: ReadonlyArray<readonly [number, number]>): readonly [number, number] => {
  const projected = Py.sum(games.map(([, p]) => p))
  return [
    Py.sum(games.map(([scored, p]) => Math.abs(scored - p))) / games.length,
    projected ? Py.sum(games.map(([scored]) => scored)) / projected - 1 : 0,
  ]
}

/** `source`'s record over his last `RECENT_GAMES` of `games`; a game it projected nothing for counts for nothing. */
export const trackRecord = (source: string, games: ReadonlyArray<readonly [number, number]>): ProjectionRecord | null => {
  const recent = games.filter(([, projected]) => projected > 0).slice(-RECENT_GAMES)
  if (recent.length === 0) return null
  const [miss, lean] = missAndLean(recent)
  return Details.projectionRecord({ source, games: recent.length, miss, lean })
}

/** `source`'s record as his drawer lists it: one, or none before any game it projected. */
export const records = (source: string, games: ReadonlyArray<readonly [number, number]>): ReadonlyArray<ProjectionRecord> => {
  const found = trackRecord(source, games)
  return found === null ? [] : [found]
}
