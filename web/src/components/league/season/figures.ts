/** How a season's records and luck are written: "2-4", ".500", "+1.6 W". */
import type { Answer, LeagueApi } from "@/lib/queries/cache";

export type SeasonLuck = Answer<LeagueApi["luck"]>;

export type TeamLuck = SeasonLuck["teams"][number];

type WinLoss = TeamLuck["all_play"];

/** "2-4", or "2-4-1" with ties. */
export function record(r: WinLoss): string {
  return r.ties ? `${r.wins}-${r.losses}-${r.ties}` : `${r.wins}-${r.losses}`;
}

/** The share of games won, a tie half one, as a record is quoted: ".500", "1.000"; a dash before any. */
export function rate(r: WinLoss): string {
  const games = r.wins + r.losses + r.ties;

  if (!games) return "—";

  return ((r.wins + r.ties / 2) / games).toFixed(3).replace(/^0/, "");
}

/** Wins over expectation, signed so it reads without the tint: "+1.6 W", "−1.0 W". */
export function luckValue(luck: number): string {
  return `${luck > 0 ? "+" : luck < 0 ? "−" : ""}${Math.abs(luck).toFixed(1)} W`;
}

/** The answer in one line: "2-4 with a .500 all-play"; all-play alone where the league plays no head-to-heads. */
export function verdict(mine: TeamLuck): string {
  const allPlay = `${rate(mine.all_play)} all-play`;

  return mine.record ? `${record(mine.record)} with a ${allPlay}` : `${allPlay} (${record(mine.all_play)})`;
}
