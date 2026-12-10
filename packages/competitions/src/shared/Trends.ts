import { Py, type RoleDependence, type UsageTrend, type UsageTrends } from "@fo/domain"
import { Effect } from "effect"

/**
 * A league's board of usage trends, as every competition picks it
 * (`competitions/trends.py`): what shows, in which order, and why.
 */

/** The most rising roles shown from the wire, and again from the league's other rosters. */
export const LIMIT = 15

/** Each rising row's reason by player id, read for the rows shown at once. */
export type Reasons<E, R> = (rows: ReadonlyArray<UsageTrend>) => Effect.Effect<ReadonlyMap<string, RoleDependence>, E, R>

/**
 * Every one of yours, rising or not, and the `limit` biggest rising roles
 * held by nobody and by rivals; the biggest lift first, breakouts ahead.
 * `reasons` is read once, for the rising rows shown alone.
 */
export const board = <E, R>(
  trends: Iterable<UsageTrend>,
  options: {
    readonly recent: string
    readonly season: string
    readonly reasons?: Reasons<E, R>
    readonly limit?: number
    readonly watchable?: boolean
  },
): Effect.Effect<UsageTrends, E, R> =>
  Effect.gen(function* () {
    const found = [...trends]
    const limit = options.limit ?? LIMIT
    const mine = found.filter((t) => t.held === "mine")
    const wire = found.filter((t) => t.held === "free" && t.rising)
    const others = (["free", "rival"] as const).flatMap((held) =>
      Py.sorted(
        found.filter((t) => t.held === held && t.rising),
        (t) => [!t.breakout, -t.lift],
      ).slice(0, limit),
    )
    const shown = Py.sorted([...mine, ...others], (t) => [!t.breakout, -t.lift, t.name])
    const asked = shown.filter((t) => t.rising && t.reason === null)
    const why = options.reasons === undefined ? new Map<string, RoleDependence>() : yield* options.reasons(asked)
    return {
      recent: options.recent,
      season: options.season,
      trends: shown.map((t) => ({ ...t, reason: t.reason ?? why.get(t.player_id) ?? null })),
      watchable: options.watchable ?? false,
      wire_rising: wire.length,
      wire_breakouts: wire.filter((t) => t.breakout).length,
    }
  })

/** The teammate whose absence his role grew in, and who is out now: the first reading that says so. */
export const boosted = (dependences: ReadonlyArray<RoleDependence>): RoleDependence | null =>
  dependences.find((d) => d.direction === "boosted") ?? null
