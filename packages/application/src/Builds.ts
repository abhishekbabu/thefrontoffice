/**
 * A league's category profile and build (`application/builds.py`): every
 * settled week against every category, and the categories punted. A league
 * won on points has none of either, so its profile is empty, its plan the
 * empty plan; the fits, the changes and
 * the buys of a league won on categories are basketball's, ported with it.
 */
import {
  type BuildBuys,
  type BuildPlan,
  type CategoryProfile,
  type CategoryRecord,
  type ProfileWeek,
  type ScheduleRow,
} from "@fo/domain"

/** Your season's settled weeks, category by category, with a record for each: `category_profile`. */
export const categoryProfile = (season: ReadonlyArray<ScheduleRow>): CategoryProfile => {
  const weeks: Array<ProfileWeek> = season.flatMap((row) =>
    Object.keys(row.categories).length > 0 ? [{ week: row.week, label: row.label, results: { ...row.categories } }] : [],
  )
  const names = [...new Set(weeks.flatMap((week) => Object.keys(week.results)))]
  const totals: Array<CategoryRecord> = names.map((name) => ({
    name,
    won: weeks.filter((week) => week.results[name] === "won").length,
    lost: weeks.filter((week) => week.results[name] === "lost").length,
    tied: weeks.filter((week) => week.results[name] === "drawn").length,
  }))
  return { weeks, totals }
}

/** The plan of a league with no categories: none punted, nothing to fit. */
export const EMPTY_PLAN: BuildPlan = { categories: [], build: { punted: [] }, fits: [], source: "forecast", changes: [] }

/** No buy: no punt, nobody to sell, or a competition that cannot shop. */
export const NO_BUYS: BuildBuys = { buys: [] }

/** Whether the league is won on categories: any settled week carries one. */
export const scoresCategories = (profile: CategoryProfile): boolean => profile.totals.length > 0
