/**
 * The free agents you are watching, in one league, and the way to star one:
 * the to-do list names an add for a watched player once his role opens.
 *
 * Kept on the server, which reads the watchlist when it writes the to-do
 * list, so a star asks for the week again.
 */
import { Command, Component, UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Effect, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { IconButton } from "@/components/ui/controls/icon-button";
import { ApiError, api } from "@/lib/api";
import { fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";
import { GetWatchlist } from "@/lib/queries/watch";
import { GetWeek } from "@/lib/queries/week";
import { wire } from "@/lib/wire";

const WatchToggleMessage = UiSchema.TaggedEnum({
  ClickedToggle: {},
  /** The watchlist after the star, as the server answered. */
  SucceededMarkWatched: { now: wire<Answer<LeagueApi["watchlist"]>>() },
  FailedMarkWatched: { message: Schema.String },
});

/** Stars one player or clears his star; the answer is the whole watchlist, and the week is asked again. */
class MarkWatched extends Command.Service<MarkWatched>()("league/MarkWatched", {
  args: { competition: Schema.String, league: Schema.String, player: Schema.String, watched: Schema.Boolean },
  success: WatchToggleMessage,
  writes: (success, { competition, league }) =>
    success._tag === "SucceededMarkWatched" ? [GetWatchlist.set({ competition, league }, success.now)] : [],
  invalidates: ({ competition, league }) => [
    GetWatchlist.entry({ competition, league }),
    GetWeek.entry({ competition, league }),
  ],
}) {
  static readonly layer = this.toLayer(({ competition, league, player, watched }) =>
    fetching(() => api.league(competition, league).markWatched({ player_id: player, watched })).pipe(
      Effect.match({
        onSuccess: (now) => WatchToggleMessage.SucceededMarkWatched({ now }),
        onFailure: (error: ApiError) => WatchToggleMessage.FailedMarkWatched({ message: error.message }),
      }),
    ),
  );
}

/**
 * Star a player nobody holds, or clear the star. The caller offers it only
 * where the drawer says he is available; the star's fill and the label carry
 * the state.
 */
const WatchToggleNoDeps = Html.component({
  name: "WatchToggle",
  props: Schema.Struct({ competition: Schema.String, league: Schema.String, player: Schema.String }),
  model: Schema.Struct({ failed: Schema.Boolean }),
  message: WatchToggleMessage,
  queries: {
    watched: { query: GetWatchlist, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
  },
  restore: false,
}).make({
  init: () => ({ failed: false }),
  update: {
    ClickedToggle: ($) =>
      $.evolve({ failed: false }).run(
        MarkWatched.make({
          competition: $.props.competition,
          league: $.props.league,
          player: $.props.player,
          watched: !watching($.queries.watched, $.props.player),
        }),
      ),
    SucceededMarkWatched: ($) => $.evolve({ failed: false }),
    FailedMarkWatched: ($) => $.evolve({ failed: true }),
  },
  view: (h, model) => {
    const on = watching(h.queries.watched, h.props.player);

    return IconButton(h, {
      key: "watch",
      props: {
        label: model.failed ? "Not saved: try again" : on ? "Watching: stop" : "Watch for a role opening",
        icon: "star",
        pressed: on,
        disabled: h.isRunning(MarkWatched),
      },
      onEmit: { Clicked: () => WatchToggleMessage.ClickedToggle() },
    });
  },
});

export const WatchToggle = WatchToggleNoDeps.pipe(Component.provide(MarkWatched.layer));

/** Whether `player` is on the watchlist `watched` holds, once it has loaded. */
export function watching(watched: AsyncResult.AsyncResult<Answer<LeagueApi["watchlist"]>, ApiError>, player: string): boolean {
  return AsyncResult.isSuccess(watched) && watched.value.player_ids.includes(player);
}
