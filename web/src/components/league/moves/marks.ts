import type { Html } from "@effect/ui/html";
import { toneText } from "@/lib/tone";
import type { Action, Pickup } from "@/lib/types";

/** What an add is for. */
const PICKUP: Record<Pickup, string> = {
  streamer: "Streamer",
  keeper: "Keeper",
};

/** What an add is for, in a word: "Streamer", "Keeper". */
export function pickupLabel(pickup: Pickup): string {
  return PICKUP[pickup];
}

/**
 * What an add of him is for and when a claim on him clears: "Keeper",
 * "Clears Wed 25 Nov · misses 1 game". The same words on a to-do add and on
 * a free agent's row; nothing for either where it has none.
 */
export function PickupMarks<M>(
  h: Html.H<M>,
  { pickup, claim }: { pickup?: Pickup | null | undefined; claim?: Action["claim"] | undefined },
) {
  return [
    pickup && h.span.key("pickup").class("font-medium text-foreground").children(PICKUP[pickup]),
    claim && h.span.key("claim").attr("class", toneText(claim.tone)).children(claim.label),
  ];
}
