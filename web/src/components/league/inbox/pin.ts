/**
 * Pin a league to head the landing page, or take its pin off.
 *
 * Kept on the server rather than in the browser: a pin is which league matters
 * to you, and that holds on every device you open the app on. The inbox is
 * asked again after it, since the server orders the leagues.
 */
import { Command, Component, UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Effect, Schema } from "effect";
import { IconButton } from "@/components/ui/controls/icon-button";
import { ApiError, api } from "@/lib/api";
import { fetching } from "@/lib/queries/cache";
import { GetInbox } from "@/lib/queries/inbox";

const PinToggleMessage = UiSchema.TaggedEnum({
  ClickedToggle: {},
  SucceededPin: {},
  FailedPin: { message: Schema.String },
});

class PinLeague extends Command.Service<PinLeague>()("landing/PinLeague", {
  args: { competition: Schema.String, league: Schema.String, pinned: Schema.Boolean },
  success: PinToggleMessage,
  invalidates: () => [GetInbox],
}) {
  static readonly layer = this.toLayer(({ competition, league, pinned }) =>
    fetching(() => api.pin({ key: competition, league_id: league, pinned })).pipe(
      Effect.match({
        onSuccess: () => PinToggleMessage.SucceededPin(),
        onFailure: (error: ApiError) => PinToggleMessage.FailedPin({ message: error.message }),
      }),
    ),
  );
}

/** The pin on a league's card: its shape and its label carry whether the league is pinned. */
const PinToggleNoDeps = Html.component({
  name: "PinToggle",
  props: Schema.Struct({ competition: Schema.String, league: Schema.String, name: Schema.String, pinned: Schema.Boolean }),
  model: Schema.Struct({ failed: Schema.Boolean }),
  message: PinToggleMessage,
  restore: false,
}).make({
  init: () => ({ failed: false }),
  update: {
    ClickedToggle: ($) =>
      $.evolve({ failed: false }).run(
        PinLeague.make({ competition: $.props.competition, league: $.props.league, pinned: !$.props.pinned }),
      ),
    SucceededPin: ($) => $.evolve({ failed: false }),
    FailedPin: ($) => $.evolve({ failed: true }),
  },
  view: (h, model) =>
    IconButton(h, {
      key: "pin",
      props: {
        label: model.failed ? "Not saved: try again" : h.props.pinned ? `Unpin ${h.props.name}` : `Pin ${h.props.name} to top`,
        icon: h.props.pinned ? "pin" : "pin-off",
        pressed: h.props.pinned,
        disabled: h.isRunning(PinLeague),
        class: "relative z-10",
      },
      onEmit: { Clicked: () => PinToggleMessage.ClickedToggle() },
    }),
});

export const PinToggle = PinToggleNoDeps.pipe(Component.provide(PinLeague.layer));
