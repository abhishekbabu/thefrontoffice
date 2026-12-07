/**
 * What can be done with the player a drawer shows, each a labeled button:
 * shop him around, plan a move with him, compare him, and keep him off the
 * table. An icon alone is a guess, and the lock was the one nobody found.
 *
 * Each is offered only where it means something: you shop and protect your
 * own players, plan with yours or one to be had, and watch one nobody holds.
 * An untouchable is never shopped, and only a competition that shops players offers it.
 */
import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { WatchToggle } from "@/components/league/moves/watch";
import { UntouchableToggle, marked, mine } from "@/components/league/untouchables/lock";
import { Button, buttonVariants } from "@/components/ui/controls/button";
import { Icon } from "@/components/ui/icon";
import { ListCompetitions } from "@/lib/queries/app";
import { GetRoster, GetUntouchables } from "@/lib/queries/teams";
import { href } from "@/lib/route";

/** The Trades page with `player` as the one being shopped. */
export function shopping(competition: string, league: string, player: string): string {
  return `${href(competition, league, "trades")}?shop=${encodeURIComponent(player)}`;
}

export const PlayerActionsEvents = UiSchema.TaggedEnum({ RequestedPlan: {}, RequestedCompare: {} });

const PlayerActionsMessage = UiSchema.TaggedEnum({ ClickedPlan: {}, ClickedCompare: {} });

export const PlayerActions = Html.component({
  name: "PlayerActions",
  props: Schema.Struct({
    competition: Schema.String,
    league: Schema.String,
    player: Schema.String,
    /** Whether nobody holds him, so he can be brought in. */
    available: Schema.Boolean,
    /** Whether he is in the comparison, and whether it has room for him. */
    compared: Schema.Boolean,
    full: Schema.Boolean,
  }),
  model: Schema.Null,
  message: PlayerActionsMessage,
  events: PlayerActionsEvents,
  queries: {
    competitions: { query: ListCompetitions, args: () => ({}) },
    // Read as the roster page and the lock read them, so a drawer opened from there asks nothing again.
    roster: {
      query: GetRoster,
      args: ({ props }) => (props.player === "" ? undefined : { competition: props.competition, league: props.league }),
    },
    marked: {
      query: GetUntouchables,
      args: ({ props, queries }) =>
        mine(queries.roster, props.player) ? { competition: props.competition, league: props.league } : undefined,
    },
  },
  restore: false,
}).make({
  init: () => null,
  update: {
    ClickedPlan: ($) => $.emit(PlayerActionsEvents.RequestedPlan()),
    ClickedCompare: ($) => $.emit(PlayerActionsEvents.RequestedCompare()),
  },
  view: (h) => {
    const { competition, league, player, available, compared, full } = h.props;
    const yours = mine(h.queries.roster, player);

    const entry = AsyncResult.isSuccess(h.queries.competitions)
      ? h.queries.competitions.value.find((c) => c.key === competition)
      : undefined;

    const shop = yours && !marked(h.queries.marked, player) && entry?.shops_players === true;

    return h.div.class("flex flex-wrap items-center gap-2 px-5 pb-3").children(
      shop &&
        h.a
          .attrs({ href: shopping(competition, league, player), class: buttonVariants({ variant: "outline", size: "sm" }) })
          .children("Shop him"),
      (yours || available) &&
        Button(h, { variant: "outline", size: "sm" })
          .on("click", PlayerActionsMessage.ClickedPlan())
          .children(Icon(h, "plus"), "Plan a move"),
      Button(h, { variant: compared ? "secondary" : "outline", size: "sm" })
        .attrs({ "aria-pressed": compared ? "true" : "false" })
        .disabled(!compared && full)
        .on("click", PlayerActionsMessage.ClickedCompare())
        .children(Icon(h, "git-compare-arrows"), compared ? "Comparing" : full ? "Compare is full" : "Compare"),
      UntouchableToggle(h, { key: "untouchable", props: { competition, league, player, labeled: true } }),
      available && WatchToggle(h, { key: "watch", props: { competition, league, player } }),
    );
  },
});
