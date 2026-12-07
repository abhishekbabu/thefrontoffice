/** What to do with a player, as a roster flags it: release him, or a strong call on his price. */
import type { BadgeVariants } from "@/components/ui/badge";

export type Act = "drop" | "sell_high" | "buy_low";

/** Each act as a chip says it. */
export const ACT_WORDS: Record<Act, string> = { drop: "Drop", sell_high: "Sell high", buy_low: "Buy low" };

/**
 * An act as its chip says it: a strong call in the words the server gives it, which while the league takes no
 * trades are his form ("Peaking") rather than a trade; a drop as itself.
 */
export function actWords(act: Act, market: { label: string } | null | undefined): string {
  return act === "drop" ? ACT_WORDS.drop : (market?.label ?? ACT_WORDS[act]);
}

/** A release is the call to make; selling is a warning; buying a lead. The chip's words say it too. */
export const ACT_VARIANTS: Record<Act, BadgeVariants["variant"]> = { drop: "fail", sell_high: "warn", buy_low: "info" };
