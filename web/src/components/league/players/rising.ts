/**
 * Today's one line on the wire's top rising role: the player whose share of
 * the game is growing most, where the to-do list does not already name him.
 * It says who and the two shares that moved, and opens the Trends page that
 * lists the rest.
 */
import { Html } from "@effect/ui/html";
import { Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { risingFree } from "@/components/league/players/trend-board";
import { Moves } from "@/components/league/players/trend-rows";
import { Card } from "@/components/ui/card";
import { Icon } from "@/components/ui/icon";
import { Label } from "@/components/ui/label";
import { pressable } from "@/lib/motion/press";
import { GetUsageTrends } from "@/lib/queries/trends";
import { href } from "@/lib/route";
import type { components } from "@/lib/schema";
import { cn } from "@/lib/utils";

type UsageTrend = components["schemas"]["UsageTrend"];

/** The wire's top rising role not among `named` (the to-do list's players); none where every one is. */
export function topRising(trends: readonly UsageTrend[], named: ReadonlySet<string>): UsageTrend | undefined {
  return risingFree(trends).find((t) => !named.has(t.player_id));
}

export const RisingRole = Html.component({
  name: "RisingRole",
  props: Schema.Struct({
    competition: Schema.String,
    league: Schema.String,
    /** Every player the to-do list already names: one of them is no news here. */
    named: Schema.Array(Schema.String),
  }),
  model: Schema.Null,
  message: Schema.Never,
  queries: {
    trends: { query: GetUsageTrends, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
  },
  restore: false,
}).make({
  init: () => null,
  update: ($) => $.model,
  view: (h) => {
    const board = AsyncResult.isSuccess(h.queries.trends) ? h.queries.trends.value : undefined;
    const top = board && topRising(board.trends, new Set(h.props.named));

    if (top === undefined) return h.span.class("contents");

    return Card(h).children(
      h.a
        .attrs({
          href: href(h.props.competition, h.props.league, "trends"),
          "aria-label": `${top.breakout ? "Breaking out" : "Rising role"}: ${top.name}. Open usage trends`,
          class: cn("flex min-h-11 items-center gap-3 px-4 py-2 text-[13px]", pressable),
        })
        .children(
          Label(h).children(top.breakout ? "Breakout" : "Rising"),
          h.span.class("min-w-0 truncate font-medium").children(top.name),
          Moves(h, top, "ml-auto max-sm:hidden"),
          Icon(h, "chevron-right", { class: "size-4 shrink-0 text-muted-foreground" }),
        ),
    );
  },
});
