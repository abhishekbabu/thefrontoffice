/**
 * A league's usage-trend board as a page reads it: which rows a filter keeps,
 * the rising roles nobody holds, and the answer the page opens on.
 */
import type { components } from "@/lib/schema";

type UsageTrend = components["schemas"]["UsageTrend"];

type UsageTrends = components["schemas"]["UsageTrends"];

/** Which of the board's rows are shown: the wire's, your own, or the whole league's. */
export type TrendFilter = "wire" | "mine" | "league";

export const FILTERS: readonly { id: TrendFilter; label: string }[] = [
  { id: "wire", label: "Wire" },
  { id: "mine", label: "Mine" },
  { id: "league", label: "League" },
];

/** The rows `filter` keeps, in the board's order. */
export function filtered(trends: readonly UsageTrend[], filter: TrendFilter): UsageTrend[] {
  if (filter === "league") return [...trends];

  return trends.filter((t) => t.held === (filter === "wire" ? "free" : "mine"));
}

/** The rising roles nobody holds, in the board's order: breakouts first, then the biggest lift. */
export function risingFree(trends: readonly UsageTrend[]): UsageTrend[] {
  return trends.filter((t) => t.held === "free" && t.rising);
}

/**
 * The answer the page opens on: how many rising roles are on the wire, and how many are breaking out — every one
 * the server counted — and, where it listed fewer, how many of them are below, so the count and the list agree.
 */
export function answer({
  wire_rising: rising,
  wire_breakouts: breaking,
  trends,
}: Pick<UsageTrends, "wire_rising" | "wire_breakouts" | "trends">): string {
  const roles = `${rising || "No"} rising role${rising === 1 ? "" : "s"} on your wire`;
  const listed = risingFree(trends).length;
  const said = breaking > 0 ? `${roles}, ${breaking} breaking out` : roles;

  return listed < rising ? `${said} · top ${listed} below` : said;
}
