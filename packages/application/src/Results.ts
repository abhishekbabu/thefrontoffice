/**
 * How a simulated score is read, the same way by every simulation
 * (`application/results.py`): a result, and a point in a range.
 */

/** What a result adds to a record: a win, half for a tie, nothing for a loss. */
export const result = (mine: number, theirs: number): number => (mine > theirs ? 1 : mine < theirs ? 0 : 0.5)

/**
 * The value `share` of the way up `ordered` (sorted, not empty): the nearest
 * rank, `ordered[ceil(share * n) - 1]`, never interpolated.
 */
export const quantile = <T extends number>(ordered: ReadonlyArray<T>, share: number): T =>
  ordered[Math.max(0, Math.ceil(share * ordered.length) - 1)]!
