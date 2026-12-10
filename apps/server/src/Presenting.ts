import { type Action, Make, Py, type Simulation, type Stat, type Summary } from "@fo/domain"
import type { Week } from "@fo/application"

/**
 * The week as a page shows it (`adapters/inbound/presenting.py`): its header
 * led by the chance of winning, and each to-do item's effect on that chance
 * in words. Presentation, so the composition root's.
 */

/** The column a chance is shown in. */
export const WIN_COLUMN = "Win"

/** Below a twentieth of a point, a change in the chance of winning reads as none. */
export const NO_CHANGE = 0.0005

/** '+2.8%', '−0.4%', or 'no change': what a move does to the chance of winning. */
export const winChange = (change: number): string =>
  Math.abs(change) < NO_CHANGE ? "no change" : `${change > 0 ? "+" : "−"}${Py.percent(Math.abs(change), 1)}`

/** `f"{x:+.0f}"`. */
const signed = (x: number): string => {
  const text = Py.fixed(x, 0)
  return text.startsWith("-") ? text : `+${text}`
}

/** One figure and its range: the chance alone hides how close it is. */
export const winChance = (forecast: Simulation.Forecast): Stat => {
  const tone = forecast.win >= 0.6 ? "good" : forecast.win <= 0.4 ? "warning" : "neutral"
  const value = `${Py.percent(forecast.win, 0)} · margin ${signed(forecast.margin.low)} to ${signed(forecast.margin.high)}`
  return Make.stat({ label: "Win chance", value: forecast.provisional ? `${value} · provisional` : value, tone })
}

/** `action` with its effect on the chance of winning in words, where it was priced. */
export const priced = (action: Action): Action => {
  if (action.win_change === null) return action
  const change = action.win_change
  const tone = change >= NO_CHANGE ? "good" : change <= -NO_CHANGE ? "warning" : "neutral"
  return { ...action, chance: Make.stat({ label: WIN_COLUMN, value: `${winChange(change)} to win`, tone }) }
}

/** The week's header led by the chance of winning, and each item's effect on it in words. */
export const week = (view: Week.WeekView): Summary => ({
  ...view.summary,
  headline: [...(view.forecast !== null ? [winChance(view.forecast)] : []), ...view.summary.headline],
  actions: view.summary.actions === null ? null : view.summary.actions.map(priced),
})
