/**
 * One to-do item on one line — its urgency, the move, what an add is for and
 * what it is worth — with everything else behind it: why, the players it swaps
 * compared, the evidence and what can be done about it. The line opens it.
 */
import type { View } from "@effect/ui";
import type { Html } from "@effect/ui/html";
import { Compared, rowName } from "@/components/league/action-row";
import { Budget, type MoveBudget } from "@/components/league/moves/budget";
import { PickupMarks } from "@/components/league/moves/marks";
import { Badge } from "@/components/ui/badge";
import { Meta } from "@/components/ui/label";
import { RangePair } from "@/components/ui/range-mark";
import { signed } from "@/lib/format";
import { toneText, type Variant } from "@/lib/tone";
import type { Action, MovePlayer, Pickup, Stat } from "@/lib/types";
import { cn } from "@/lib/utils";

export type Gain = NonNullable<Action["gain"]>;

/** "+7.4 fpts", "+17.4 pts · GW15-18": what a move adds, as its row says it. */
export function gained(gain: Gain): string {
  return [`${signed(gain.value)} ${gain.unit}`, gain.over].filter(Boolean).join(" · ");
}

/**
 * What a list of moves adds together — "+30.6 pts" — where every one is counted
 * in the same unit; null where any is not, or none is counted.
 */
export function summed(gains: readonly (Gain | null | undefined)[]): string | null {
  const counted = gains.filter((gain): gain is Gain => gain != null);
  const units = new Set(counted.map((gain) => gain.unit));

  if (counted.length === 0 || units.size !== 1) return null;

  return `${signed(counted.reduce((sum, gain) => sum + gain.value, 0))} ${[...units][0]}`;
}

/** The end of his range a start the odds turned is for, as its line tags it. */
export const STANCE: Readonly<Record<NonNullable<NonNullable<Action["ranges"]>["stance"]>, string>> = {
  chase: "ceiling",
  protect: "floor",
};

/** What the line offers to open: the players compared, where it swaps more than one, else the rest of it. */
const affordance = (players: readonly MovePlayer[]) => (players.length > 1 ? "compare" : "more");

export function TodoLine<M, C extends View.Children<M> = [], B extends View.Children<M> = []>(
  h: Html.H<M>,
  {
    key,
    badge,
    title,
    reason,
    when = "",
    pickup = null,
    gain = null,
    chance = null,
    ranges = null,
    budget = [],
    claim = null,
    evidence = [],
    players = [],
    below,
    children,
  }: {
    key: string;
    badge: { label: string; variant: Variant };
    title: string;
    reason: string;
    when?: string | undefined;
    pickup?: Pickup | null | undefined;
    gain?: Gain | null | undefined;
    chance?: Stat | null | undefined;
    /** For a start/sit, both players' simulated weeks, and whether the odds turned it. */
    ranges?: Action["ranges"] | undefined;
    budget?: readonly MoveBudget[] | undefined;
    claim?: Action["claim"] | undefined;
    evidence?: Action["evidence"] | undefined;
    players?: readonly MovePlayer[] | undefined;
    /** Under the line whether or not it is open: an overruling verdict. */
    below?: B | undefined;
    /** Inside, after the comparison: the controls and anything else to act on. */
    children?: C | undefined;
  },
) {
  return h.li
    .key(key)
    .class("border-t border-border [view-transition-class:row] first:border-t-0")
    .style({ viewTransitionName: rowName("row", key) })
    .children(
      h.details.class("group").children(
        h.summary
          .class(
            "flex min-h-11 cursor-pointer list-none items-center gap-2 px-4 py-2 hover:bg-muted [&::-webkit-details-marker]:hidden",
          )
          .children(
            Badge(h, { variant: badge.variant, appearance: "status", class: "shrink-0" }).children(badge.label),
            // The move is the answer: on a phone it wraps to a second line rather than losing its end.
            h.span.class("min-w-0 flex-1 text-[13.5px] font-medium max-sm:line-clamp-2 sm:truncate").children(title),
            pickup && Meta(h, { class: "shrink-0 max-sm:hidden" }).children(...PickupMarks(h, { pickup })),
            // A start the odds turned says which end of his range it is for, in a word.
            ranges?.stance &&
              Badge(h, { variant: "info", appearance: "pill", class: "shrink-0" }).children([ranges.category, STANCE[ranges.stance]].filter(Boolean).join(" ")),
            gain && h.span.class("shrink-0 font-mono text-[12px] font-semibold tabular-nums").children(gained(gain)),
            // The sign is in the words; the color only lets a cost be found at a glance.
            chance &&
              h.span
                .attr("class", cn("shrink-0 font-mono text-[12px] tabular-nums max-sm:hidden", toneText(chance.tone)))
                .children(chance.value),
            // The whole line opens it; on a phone the word gives its room to the move.
            Meta(h, { class: "shrink-0 underline-offset-2 group-open:underline max-sm:hidden" }).children(affordance(players)),
          ),
        h.div.class("flex flex-col gap-1.5 px-4 pb-3").children(
          Meta(h, { as: "div", class: "flex flex-wrap gap-x-2" }).children(
            ...PickupMarks(h, { pickup, claim }),
            chance && h.span.attr("class", toneText(chance.tone)).children(chance.value),
            when && h.span(when),
          ),
          Budget(h, { budget }),
          reason && h.div.class("text-[12.5px] text-muted-foreground").children(reason),
          ranges && RangePair(h, { key: `ranges-${key}`, ranges }),
          players.length > 1 && Compared(h, { key, players }),
          evidence.length > 0 &&
            h.ul.class("flex flex-col gap-1").children(
              evidence.map((line, i) =>
                h.li
                  .key(`${line.label}-${i}`)
                  .class("text-[12px] text-muted-foreground")
                  .children(h.span.class("font-medium text-foreground").children(line.label), " ", line.value),
              ),
            ),
          children,
        ),
      ),
      below && h.div.class("px-4 pb-3").children(below),
    );
}
