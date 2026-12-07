/**
 * How the accuracy page words what the server measured: the verdict that heads
 * it, a bucket's range, a drift's tone, and one line per kind of call. Every
 * figure is the server's; these only say it.
 */
import type { Accuracy } from "@/lib/queries/moves";
import type { Stat } from "@/lib/types";

export type Calibration = NonNullable<Accuracy["weeks"]>;

type Bucket = Calibration["buckets"][number];

type Drift = Bucket["drift"];

type Grade = Accuracy["grades"][number];

export type Call = Accuracy["calls"][number];

/** "20–30%": the chances a bucket holds. */
export function range(bucket: Pick<Bucket, "low" | "high">): string {
  return `${Math.round(bucket.low * 100)}–${Math.round(bucket.high * 100)}%`;
}

/** Each drift as a word and a tone, so its state reads without the colour. */
export const DRIFT: Record<Drift, { word: string; tone: Stat["tone"] }> = {
  right: { word: "good", tone: "good" },
  low: { word: "too low", tone: "warning" },
  high: { word: "too high", tone: "warning" },
};

const OVERALL: Record<Drift, string> = {
  right: "well calibrated",
  low: "too low: you win more than said",
  high: "too high: you win less than said",
};

const BUCKET: Record<Exclude<Drift, "right">, string> = { low: "win more than said", high: "win less than said" };

/**
 * The answer the page opens on: how the week's chances held up overall, then the
 * bucket furthest off, where one is: "Win chances are well calibrated; 20–30%
 * calls win more than said". Null before any week is settled.
 */
export function verdict(weeks: Calibration): string | null {
  if (weeks.drift === null || weeks.drift === undefined) return null;

  const off = weeks.buckets
    .filter((b): b is Bucket & { drift: "low" | "high" } => b.drift !== "right")
    .reduce<(Bucket & { drift: "low" | "high" }) | undefined>(
      (worst, b) => (worst && Math.abs(worst.won - worst.predicted) >= Math.abs(b.won - b.predicted) ? worst : b),
      undefined,
    );

  const lead = `Win chances are ${OVERALL[weeks.drift]}`;

  return off && weeks.drift === "right" ? `${lead}; ${range(off)} calls ${BUCKET[off.drift]}` : lead;
}

const KIND: Record<Grade["kind"], { label: string; hit: string }> = {
  streamer: { label: "Streamers", hit: "paid off" },
  trade: { label: "Trades", hit: "ahead since" },
  market: { label: "Market calls", hit: "went as called" },
};

/** "Streamers 12 · paid off 7 of 10": a kind of call, counted. */
export function gradeLine(grade: Grade): string {
  const { label, hit } = KIND[grade.kind];
  const graded = grade.graded ? ` · ${hit} ${grade.hits} of ${grade.graded}` : " · none settled yet";

  return `${label} ${grade.made}${graded}`;
}
