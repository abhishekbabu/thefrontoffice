/**
 * The one lines said apart from a league's own live chances, so neither reads
 * as the calls made in it: the season replayed after the fact, and every
 * league's weeks pooled.
 */
import type { Calibration } from "@/panels/accuracy/read";

const READ = {
  right: "well calibrated",
  low: "chances too low",
  high: "chances too high",
} as const;

/** "Replayed after the fact: 72 matchups, well calibrated". Null where nothing was replayed. */
export function replayLine(replayed: Calibration): string | null {
  if (replayed.drift === null || replayed.drift === undefined) return null;

  return `Replayed after the fact: ${replayed.matchups} matchups, ${READ[replayed.drift]}`;
}

/** "Pooled across 3 leagues: 41 weeks, well calibrated". Null where nothing is settled in any. */
export function pooledLine(pooled: Calibration, leagues: number): string | null {
  if (pooled.drift === null || pooled.drift === undefined) return null;

  return `Pooled across ${leagues} leagues: ${pooled.matchups} weeks, ${READ[pooled.drift]}`;
}
