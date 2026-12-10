import { Make, Py, type Stat } from "@fo/domain"

/**
 * What players have scored since a round, alike in every competition that
 * scores in points (`competitions/scored.py`): each player's points by the
 * round he played them in, summed from the round on.
 */

/**
 * Each player's points from `week` on, and in how many of `unit`: '38.4 pts
 * in 3 games'. A player who has played nothing since is left out, rather than
 * shown at nought: nought is a score.
 */
export const since = (
  played: ReadonlyMap<string, ReadonlyArray<readonly [number, number]>>,
  week: number,
  unit: string,
  measure = "pts",
): Record<string, Stat> => {
  const found: Record<string, Stat> = {}
  for (const [playerId, games] of played) {
    const counted = games.filter(([round]) => round >= week).map(([, points]) => points)
    if (counted.length > 0) {
      found[playerId] = Make.stat({
        label: "Since",
        value: `${Py.fixed(Py.sum(counted), 1)} ${measure} in ${counted.length} ${unit}${counted.length === 1 ? "" : "s"}`,
      })
    }
  }
  return found
}
