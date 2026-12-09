import { Make, Py, type Stat } from "@fo/domain"
import * as Dates from "./Dates"

/**
 * What the app shows of a player's injury, the same whoever reported it
 * (`competitions/injuries.py`): the part every competition's drawer reads.
 */

/** What is hurt, under one label whichever platform said it. */
export const BODY_PART = "Body part"

/** '~22 Nov': an estimate, and it says so. */
export const approximately = (back: Dates.Day): string => `~${Dates.dayMonth(back)}`

/**
 * An Injury group's figures: the status, what is hurt, when he is back as
 * `back` reads the day, and the latest word under the day it was said. A word
 * that says only the status again is left out.
 */
export const injuryStats = (
  status: string,
  options: {
    readonly injury?: string
    readonly returns?: Dates.Day | null
    readonly comment?: string
    readonly updated?: Dates.Day | null
    readonly url?: string
    readonly back?: (day: Dates.Day) => string
  } = {},
): ReadonlyArray<Stat> => {
  const { injury = "", returns = null, comment = "", updated = null, url = "", back = approximately } = options
  const stats = [Make.stat({ label: "Status", value: status, tone: "warning" })]
  if (injury) stats.push(Make.stat({ label: BODY_PART, value: injury }))
  if (returns !== null) stats.push(Make.stat({ label: "Back", value: back(returns) }))
  if (comment && Py.casefold(comment) !== Py.casefold(status)) {
    stats.push(Make.stat({ label: updated === null ? "Latest" : Dates.weekdayDayMonth(updated), value: comment, url }))
  }
  return stats
}
