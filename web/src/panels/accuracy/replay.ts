/**
 * The replay's one line: the season's finished weeks played again after the
 * fact, said apart from the live chances so it never reads as the calls made.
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
