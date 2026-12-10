/**
 * The week's contest as margins, read off the week and the forecast already
 * made of it (`application/contest.py`): nothing simulated again, so the
 * margins a page shows and the chances the list was ranked on are one reading.
 *
 * A points week here; the categories contest is basketball's, ported with its
 * category simulation.
 */
import type { Action, Contest, ContestMove, Side, Simulation, Summary } from "@fo/domain"

/**
 * The games a side's lineup has still to play this period: its starts left
 * where the provider counts them, else its rows' games summed; null where nothing says.
 */
export const gamesLeft = (side: Side | null): number | null => {
  if (side !== null && side.starts_left !== null) return side.starts_left
  const counts = side === null ? [] : side.lineup.flatMap((spot) => (spot.games_left === null ? [] : [spot.games_left]))
  return counts.length > 0 ? counts.reduce((a, b) => a + b, 0) : null
}

/** Each move that raises the chance of winning, by how much, most first. */
const pointsMoves = (actions: ReadonlyArray<Action>): Array<ContestMove> =>
  actions
    .flatMap((a) => (a.win_change !== null && a.win_change > 0 ? [[a, a.win_change] as const] : []))
    // Stable, as Python's `sorted` is.
    .sort(([, a], [, b]) => b - a)
    .map(([a, win_change]) => ({ key: a.key || a.title, title: a.title, flips: [], costs: [], win_change, day: a.day }))

/** The week `forecast` played out, as margins, with the moves on `summary`'s list that turn one. */
export const contest = (summary: Summary, forecast: Simulation.Forecast): Contest => {
  const actions = (summary.actions ?? []).filter((a) => a.mark.hidden === null)
  return {
    format: "points",
    win: forecast.win,
    margin: forecast.margin,
    lines: [],
    moves: pointsMoves(actions),
    games_mine: gamesLeft(summary.mine),
    games_theirs: gamesLeft(summary.opponent),
  }
}
