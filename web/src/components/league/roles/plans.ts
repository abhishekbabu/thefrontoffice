/**
 * Moves planned for a later day — "when Schröder returns, drop Reaves" — and
 * the way to plan and forget one. Kept on the server, which puts each on the
 * week's to-do list on its day and refuses a drop of an untouchable; so the
 * week is read again once one is made or forgotten.
 */
import { Command, Component, UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Effect, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { IconButton } from "@/components/ui/controls/icon-button";
import { Label } from "@/components/ui/label";
import { ListCard, ListRow } from "@/components/ui/list";
import { ApiError, api } from "@/lib/api";
import { dayLabel, dayMonth } from "@/lib/days";
import { fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";
import { GetPlans } from "@/lib/queries/plans";
import { GetWeek } from "@/lib/queries/week";
import { wire } from "@/lib/wire";

type Plan = Answer<LeagueApi["plans"]>;

/** One message set for planning and forgetting, so both commands answer either component. */
const PlanMessage = UiSchema.TaggedEnum({
  Clicked: {},
  ClickedRemove: { move: Schema.String },
  /** Every planned move after the change, as the server answered. */
  SucceededPlan: { now: wire<Plan>() },
  FailedPlan: { message: Schema.String },
});

const Draft = Schema.Struct({
  day: Schema.String,
  drop_id: Schema.String,
  drop_name: Schema.String,
  returning: Schema.String,
});

const answered = (now: Plan) => PlanMessage.SucceededPlan({ now });
const failed = (error: ApiError) => PlanMessage.FailedPlan({ message: error.message });

/** Plans one drop for its day; the answer is every planned move, written straight into the list. */
class PlanMove extends Command.Service<PlanMove>()("league/PlanMove", {
  args: { competition: Schema.String, league: Schema.String, draft: Draft },
  success: PlanMessage,
  writes: (success, { competition, league }) =>
    success._tag === "SucceededPlan" ? [GetPlans.set({ competition, league }, success.now)] : [],
  // The list itself too, which the write then leaves fresh rather than asked again.
  invalidates: ({ competition, league }) => [GetPlans.entry({ competition, league }), GetWeek.entry({ competition, league })],
}) {
  static readonly layer = this.toLayer(({ competition, league, draft }) =>
    fetching(() => api.league(competition, league).plan(draft)).pipe(Effect.match({ onSuccess: answered, onFailure: failed })),
  );
}

/** Forgets one planned move. */
class UnplanMove extends Command.Service<UnplanMove>()("league/UnplanMove", {
  args: { competition: Schema.String, league: Schema.String, move: Schema.String },
  success: PlanMessage,
  writes: (success, { competition, league }) =>
    success._tag === "SucceededPlan" ? [GetPlans.set({ competition, league }, success.now)] : [],
  // The list itself too, which the write then leaves fresh rather than asked again.
  invalidates: ({ competition, league }) => [GetPlans.entry({ competition, league }), GetWeek.entry({ competition, league })],
}) {
  static readonly layer = this.toLayer(({ competition, league, move }) =>
    fetching(() => api.league(competition, league).unplan(move)).pipe(Effect.match({ onSuccess: answered, onFailure: failed })),
  );
}

/**
 * Plan to drop one of yours on the day a teammate is due back. Pressed, and
 * not offered again, once that drop is planned for that day.
 */
const PlanDropNoDeps = Html.component({
  name: "PlanDrop",
  props: Schema.Struct({ competition: Schema.String, league: Schema.String, draft: Draft }),
  model: Schema.Struct({ failed: Schema.String }),
  message: PlanMessage,
  queries: {
    plans: { query: GetPlans, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
  },
  restore: false,
}).make({
  init: () => ({ failed: "" }),
  update: {
    Clicked: ($) =>
      $.evolve({ failed: "" }).run(PlanMove.make({ competition: $.props.competition, league: $.props.league, draft: $.props.draft })),
    ClickedRemove: ($) => $.evolve({ failed: "" }),
    SucceededPlan: ($) => $.evolve({ failed: "" }),
    FailedPlan: ($, { message }) => $.evolve({ failed: message }),
  },
  view: (h, model) => {
    const { draft } = h.props;
    const moves = AsyncResult.isSuccess(h.queries.plans) ? h.queries.plans.value.moves : [];
    const planned = moves.some((m) => m.day === draft.day && m.drop_id === draft.drop_id);
    const said = `drop ${draft.drop_name} ${dayMonth(draft.day)}`;

    return IconButton(h, {
      key: "plan",
      props: {
        label: model.failed ? `Not planned: ${model.failed}` : planned ? `Planned: ${said}` : `Plan: ${said}`,
        icon: planned ? "check" : "plus",
        pressed: planned,
        disabled: planned || h.isRunning(PlanMove),
      },
      onEmit: { Clicked: () => PlanMessage.Clicked() },
    });
  },
});

export const PlanDrop = PlanDropNoDeps.pipe(Component.provide(PlanMove.layer));

/**
 * Every move you planned, soonest first, each with the way to forget it; nothing where none is. A move the
 * rosters have overtaken stays, struck through and saying why it is void, until you forget it.
 */
const PlannedMovesNoDeps = Html.component({
  name: "PlannedMoves",
  props: Schema.Struct({ competition: Schema.String, league: Schema.String }),
  model: Schema.Struct({ failed: Schema.Boolean }),
  message: PlanMessage,
  queries: {
    plans: { query: GetPlans, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
  },
  restore: false,
}).make({
  init: () => ({ failed: false }),
  update: {
    Clicked: ($) => $.evolve({ failed: false }),
    ClickedRemove: ($, { move }) =>
      $.evolve({ failed: false }).run(UnplanMove.make({ competition: $.props.competition, league: $.props.league, move })),
    SucceededPlan: ($) => $.evolve({ failed: false }),
    FailedPlan: ($) => $.evolve({ failed: true }),
  },
  view: (h, model) => {
    const moves = AsyncResult.isSuccess(h.queries.plans) ? h.queries.plans.value.moves : [];

    // A view draws something: with nothing planned, an empty box that takes no room.
    if (moves.length === 0) return h.div.class("contents");

    return ListCard(h, {
      title: "Planned",
      count: model.failed ? "Not removed: try again" : `${moves.length} planned`,
      children: moves.map((move) =>
        ListRow(h)
          .key(move.move_id)
          .children(
            Label(h, { class: "w-24 shrink-0" }).children(dayLabel(move.day)),
            h.span
              .class("min-w-0 flex-1 truncate")
              .children(
                h.span.class(move.void ? "font-medium text-muted-foreground line-through" : "font-medium").children(title(move)),
                move.void
                  ? h.span.class("text-muted-foreground").children(` — void: ${move.void}`)
                  : move.returning && h.span.class("text-muted-foreground").children(` — when ${move.returning} is back`),
              ),
            IconButton(h, {
              key: `remove-${move.move_id}`,
              props: { label: `Forget: ${title(move)}`, icon: "x", disabled: h.isRunning(UnplanMove) },
              onEmit: { Clicked: () => PlanMessage.ClickedRemove({ move: move.move_id }) },
            }),
          ),
      ),
    });
  },
});

export const PlannedMoves = PlannedMovesNoDeps.pipe(Component.provide(UnplanMove.layer));

/** "Add Paul Reed, drop Austin Reaves": the move, as an instruction. */
export function title(move: Plan["moves"][number]): string {
  const parts = [
    ...(move.add_id ? [`add ${move.add_name || move.add_id}`] : []),
    ...(move.drop_id ? [`drop ${move.drop_name || move.drop_id}`] : []),
  ];

  const said = parts.join(", ");

  return said.charAt(0).toUpperCase() + said.slice(1);
}
