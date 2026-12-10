/**
 * What a player is worth this week, as every competition reads it: recent
 * form beside the outlook, nudged by usage (`competitions/worth.py`).
 */

/** The share of a player's worth that is his recent form; the rest is his outlook. */
export const FORM_WEIGHT = 0.5

/** The most usage moves a worth, either way: a tenth. */
export const USAGE_SWING = 0.1

/** `FORM_WEIGHT` of `recent` and the rest `ahead`; either alone where the other is unknown, null with neither. */
export const blend = (recent: number | null, ahead: number | null): number | null => {
  if (recent === null) return ahead
  if (ahead === null) return recent
  return FORM_WEIGHT * recent + (1 - FORM_WEIGHT) * ahead
}

/**
 * What a player's usage over his last games multiplies his worth by: 1 ±
 * `USAGE_SWING`, or 1. `readings` are his share of the game, oldest first.
 * At least `steadyFrom` in every one is steady; a gap of `swingsBy` between
 * his most and least is a swing, unless his role grew. Fewer than `fewest`
 * readings say nothing.
 */
export const usage = (
  readings: ReadonlyArray<number>,
  options: { readonly steadyFrom: number; readonly swingsBy: number; readonly fewest: number; readonly grew?: boolean },
): number => {
  if (readings.length < options.fewest) return 1
  const most = Math.max(...readings)
  const least = Math.min(...readings)
  if (least >= options.steadyFrom) return 1 + USAGE_SWING
  const grew = (options.grew ?? false) || readings.at(-1) === most
  if (!grew && most - least >= options.swingsBy) return 1 - USAGE_SWING
  return 1
}
