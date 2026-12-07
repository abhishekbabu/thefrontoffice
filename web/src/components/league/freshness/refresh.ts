/**
 * Reading a league from its platform again: the page header's control, and the
 * freshness banner's "Sync now".
 */
import { Component, Command, UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Effect, Schema } from "effect";
import { IconButton } from "@/components/ui/controls/icon-button";
import { ApiError, api } from "@/lib/api";
import { ListLeagues } from "@/lib/queries/app";
import { fetching, tags } from "@/lib/queries/cache";

const RefreshMessage = UiSchema.TaggedEnum({
  ClickedRefresh: {},
  SucceededRefreshLeague: {},
  FailedRefreshLeague: { message: Schema.String },
});

/**
 * Reads the league from its platform again, rather than from what the server
 * keeps of it: right after a move, a kept roster is an hour behind it.
 *
 * Every answer about the league goes stale with it, and so does the league
 * list, which carries the week being played.
 */
class RefreshLeague extends Command.Service<RefreshLeague>()("league/RefreshLeague", {
  args: { competition: Schema.String, league: Schema.String },
  success: RefreshMessage,
  invalidates: () => [tags.league, ListLeagues],
}) {
  static readonly layer = this.toLayer(({ competition, league }) =>
    fetching(() => api.league(competition, league).refresh()).pipe(
      Effect.match({
        onSuccess: () => RefreshMessage.SucceededRefreshLeague(),
        onFailure: (error: ApiError) => RefreshMessage.FailedRefreshLeague({ message: error.message }),
      }),
    ),
  );
}

const RefreshNoDeps = Html.component({
  name: "Refresh",
  props: Schema.Struct({
    competition: Schema.String,
    league: Schema.String,
    /** What the control is called: "Refresh" in a page's header, "Sync now" in the freshness banner. */
    label: Schema.optional(Schema.String),
  }),
  model: Schema.Struct({ failed: Schema.NullOr(Schema.String) }),
  message: RefreshMessage,
}).make({
  init: () => ({ failed: null }),
  update: {
    ClickedRefresh: ($) =>
      $.evolve({ failed: null }).run(RefreshLeague.make({ competition: $.props.competition, league: $.props.league })),
    SucceededRefreshLeague: ($) => $.evolve({ failed: null }),
    FailedRefreshLeague: ($, { message }) => $.evolve({ failed: message }),
  },
  view: (h, model) => {
    const pending = h.isRunning(RefreshLeague);
    const label = h.props.label ?? "Refresh";

    return IconButton(h, {
      key: "refresh",
      props: {
        label: model.failed === null ? label : `${label} failed: ${model.failed}`,
        icon: "rotate-cw",
        iconClass: pending ? "motion-safe:animate-spin" : undefined,
        disabled: pending,
      },
      onEmit: { Clicked: () => RefreshMessage.ClickedRefresh() },
    });
  },
});

/** Reads one league from its platform again: the header's control, and the freshness banner's "Sync now". */
export const Refresh = RefreshNoDeps.pipe(Component.provide(RefreshLeague.layer));
