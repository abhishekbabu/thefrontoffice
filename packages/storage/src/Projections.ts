import type { ProjectionLog } from "@fo/domain"
import type { DiskCache } from "@fo/platforms"
import { Duration, Effect, Option } from "effect"

/**
 * Pre-game projections on disk (`storage/projections.py`): each period's
 * figure a player, one prefix a competition, beside the manager's decisions
 * in the items cache. Kept for a season.
 */

/** A season and its playoffs. */
export const KEEP_FOR = Duration.days(200)

/** FPL's gameweek xP. */
export const FPL_PREFIX = "fpl-xp:"

const isRecord = (value: unknown): value is Readonly<Record<string, unknown>> =>
  typeof value === "object" && value !== null && !Array.isArray(value)

/** One competition's projections, under its own `prefix` in `cache`. */
export const projections = (cache: DiskCache.DiskCache, prefix: string): ProjectionLog => ({
  week: (season, week) =>
    Effect.map(cache.lookup(`${prefix}${season}:${week}`, KEEP_FOR), (hit) =>
      Option.flatMap(hit, ({ value }) =>
        isRecord(value) ? Option.some(Object.fromEntries(Object.entries(value).map(([pid, points]) => [pid, Number(points)]))) : Option.none(),
      ),
    ),
  keep: (season, week, kept) => cache.set(`${prefix}${season}:${week}`, kept),
})
