/**
 * What to bid on a free agent where waivers go to blind bids: the server's
 * suggestion for his position, which beats most of the league's past winning
 * bids there, with the median and top behind it. Shown only where the league
 * sends bids, so a league without them shows nothing.
 */
import type { ManagerProfiles } from "@/components/league/managers/profiles";

export type PositionBids = ManagerProfiles["bids"][number];

/** The column holding a player's position in every competition's table (the server's `POSITION_COLUMN`). */
export const POSITION = "Pos";

/** The column holding what to bid on a free agent, where the league's waivers take blind bids. */
export const BID = "Bid";

/** A player's first listed position — "PG" of "PG,SG" — which is what the server groups bids under. */
function primary(position: string): string {
  return position.replace("/", ",").split(",")[0]!.trim();
}

/** The bids at his position; none where the league has no blind bids or none at it. */
export function bidFor(profiles: ManagerProfiles | undefined, position: string | undefined): PositionBids | undefined {
  const key = position ? primary(position) : "";

  return key ? profiles?.bids.find((b) => b.position === key) : undefined;
}

/** "$9". */
export function bidText(bid: PositionBids): string {
  return `$${bid.suggested}`;
}

/**
 * "Beats 83% of past winning WR bids · 12 won: median $7, top $31"; where the
 * position has too few, the suggestion is read off every position's.
 */
export function bidNote(bid: PositionBids): string {
  const median = Number.isInteger(bid.median) ? bid.median : bid.median.toFixed(1);
  const scope = bid.pooled ? `every position's past winning bids (few at ${bid.position})` : `past winning ${bid.position} bids`;

  return `Beats ${Math.round(bid.beats * 100)}% of ${scope} · ${bid.bids} won: median $${median}, top $${bid.top}`;
}
