/**
 * The weeks your lineups changed, one line each: the categories the best lineups
 * would have won, and the result where it would have turned.
 */
import type { Html } from "@effect/ui/html";
import type { SeasonLuck } from "@/components/league/season/figures";
import { estimated } from "@/components/league/season/benched";
import { ListCard, ListRow } from "@/components/ui/list";

type Cost = SeasonLuck["costs"][number];

const SHORT: Record<Cost["was"], string> = { win: "W", loss: "L", tie: "T" };

/** "L → W" where the result would have turned; empty where it would not. */
export function turned(cost: Cost): string {
  return cost.could === cost.was ? "" : `${SHORT[cost.was]} → ${SHORT[cost.could]}`;
}

/** Every week the best lineups would have changed, gated on there being one. */
export function CostCard<M>(h: Html.H<M>, { luck }: { luck: SeasonLuck }) {
  if (luck.costs.length === 0) return null;

  const flips = luck.costs.filter((cost) => cost.could !== cost.was).length;

  return ListCard(h, {
    title: "Weeks lineups cost",
    count: flips ? `${flips} result${flips === 1 ? "" : "s"}` : `${luck.costs.length}`,
    children: luck.costs.map((cost) =>
      ListRow(h)
        .key(`${cost.week}`)
        .children(
          h.span.class("w-28 shrink-0 font-mono text-[12px] text-muted-foreground").children(`Wk ${cost.week}${estimated(cost)}`),
          h.span.class("min-w-0 flex-1 truncate text-[13.5px]").children(cost.categories.join(", ") || "—"),
          h.span.class("shrink-0 font-mono text-[12.5px] tabular-nums text-warn").children(turned(cost)),
        ),
    ),
  });
}
