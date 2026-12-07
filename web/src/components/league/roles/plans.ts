/**
 * Moves planned for a later day — "when Schröder returns, drop Reaves" — and
 * the way to plan, change and forget one. Kept on the server, which puts each on
 * the week's to-do list on its day and refuses a drop of an untouchable; so the
 * week is read again once one is made, changed or forgotten.
 */
import { Command, Component, Subscription, UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Effect, Schema, Stream } from "effect";
import { AsyncResult } from "effect/reactivity";
import type { PlanDraft } from "@/components/league/roles/plan-form";
import { IconButton } from "@/components/ui/controls/icon-button";
import { Label } from "@/components/ui/label";
import { ListCard, ListRow } from "@/components/ui/list";
import { Loading } from "@/components/ui/state";
import { ApiError, api } from "@/lib/api";
import { dayLabel, dayMonth } from "@/lib/days";
import { fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";
import { GetPlans } from "@/lib/queries/plans";
import { GetRoster } from "@/lib/queries/teams";
import { GetWeek } from "@/lib/queries/week";
import { wire } from "@/lib/wire";

type Plan = Answer<LeagueApi["plans"]>;

/** The form, read only once a plan is opened: it stays out of the first paint. */
const PlanForm = Component.lazy("PlanForm", () => import("@/components/league/roles/plan-form").then((m) => m.PlanForm));

type Planned = Plan["moves"][number];

const PlanDropMessage = UiSchema.TaggedEnum({
  Clicked: {},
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

/** Plans one drop for its day; the answer is every planned move, written straight into the list. */
class PlanMove extends Command.Service<PlanMove>()("league/PlanMove", {
  args: { competition: Schema.String, league: Schema.String, draft: Draft },
  success: PlanDropMessage,
  writes: (success, { competition, league }) =>
    success._tag === "SucceededPlan" ? [GetPlans.set({ competition, league }, success.now)] : [],
  // The list itself too, which the write then leaves fresh rather than asked again.
  invalidates: ({ competition, league }) => [GetPlans.entry({ competition, league }), GetWeek.entry({ competition, league })],
}) {
  static readonly layer = this.toLayer(({ competition, league, draft }) =>
    fetching(() => api.league(competition, league).plan(draft)).pipe(
      Effect.match({
        onSuccess: (now) => PlanDropMessage.SucceededPlan({ now }),
        onFailure: (error: ApiError) => PlanDropMessage.FailedPlan({ message: error.message }),
      }),
    ),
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
  message: PlanDropMessage,
  queries: {
    plans: { query: GetPlans, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
  },
  restore: false,
}).make({
  init: () => ({ failed: "" }),
  update: {
    Clicked: ($) =>
      $.evolve({ failed: "" }).run(PlanMove.make({ competition: $.props.competition, league: $.props.league, draft: $.props.draft })),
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
      onEmit: { Clicked: () => PlanDropMessage.Clicked() },
    });
  },
});

export const PlanDrop = PlanDropNoDeps.pipe(Component.provide(PlanMove.layer));

const PlannedMovesMessage = UiSchema.TaggedEnum({
  ClickedPlan: {},
  ClickedEdit: { move: Schema.String },
  ClickedRemove: { move: Schema.String },
  SavedPlanForm: {},
  RequestedClosePlanForm: {},
  /** Every planned move after the change, as the server answered. */
  SucceededUnplan: { now: wire<Plan>() },
  FailedUnplan: { message: Schema.String },
});

/** Forgets one planned move. */
class UnplanMove extends Command.Service<UnplanMove>()("league/UnplanMove", {
  args: { competition: Schema.String, league: Schema.String, move: Schema.String },
  success: PlannedMovesMessage,
  writes: (success, { competition, league }) =>
    success._tag === "SucceededUnplan" ? [GetPlans.set({ competition, league }, success.now)] : [],
  // The list itself too, which the write then leaves fresh rather than asked again.
  invalidates: ({ competition, league }) => [GetPlans.entry({ competition, league }), GetWeek.entry({ competition, league })],
}) {
  static readonly layer = this.toLayer(({ competition, league, move }) =>
    fetching(() => api.league(competition, league).unplan(move)).pipe(
      Effect.match({
        onSuccess: (now) => PlannedMovesMessage.SucceededUnplan({ now }),
        onFailure: (error: ApiError) => PlannedMovesMessage.FailedUnplan({ message: error.message }),
      }),
    ),
  );
}

/** A planned move as the form starts from it. */
export function draftOf(move: Planned): PlanDraft {
  const { day, drop_id, drop_name, add_id, add_name, returning } = move;

  return { day, drop_id, drop_name, add_id, add_name, returning };
}

/**
 * Every move you planned, soonest first, each with the way to change or forget it, and the way to plan
 * another: a day, who comes in by name, who goes from your roster. A move the rosters have overtaken stays,
 * struck through and saying why it is void, and one carried out says when it was done, until you forget it. `player`, where given, narrows the list to
 * the moves he is in and starts a new plan from him: a drawer's.
 */
const PlannedMovesNoDeps = Html.component({
  name: "PlannedMoves",
  props: Schema.Struct({
    competition: Schema.String,
    league: Schema.String,
    /** The drawer's player: a plan starts by dropping him where he is yours, else by bringing him in where `open`. */
    player: Schema.optional(Schema.Struct({ id: Schema.String, name: Schema.String, open: Schema.Boolean })),
    /** How many times a new plan was asked for from outside (a drawer's Plan move): each new count opens the form. */
    asked: Schema.optional(Schema.Number),
  }),
  model: Schema.Struct({ failed: Schema.Boolean, editing: Schema.NullOr(Schema.String) }),
  message: PlannedMovesMessage,
  queries: {
    plans: { query: GetPlans, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
    // Your roster, as the roster page first reads it: whether the drawer's player is yours to drop.
    roster: {
      query: GetRoster,
      args: ({ props }) => (props.player ? { competition: props.competition, league: props.league } : undefined),
    },
  },
  restore: false,
}).make({
  init: () => ({ failed: false, editing: null }),
  subscriptions: ({ props }) => [
    (props.asked ?? 0) > 0 &&
      Subscription.make("asked", props.asked ?? 0, () => Stream.make(PlannedMovesMessage.ClickedPlan())),
  ],
  update: {
    ClickedPlan: ($) => $.evolve({ editing: "" }),
    ClickedEdit: ($, { move }) => $.evolve({ editing: move }),
    ClickedRemove: ($, { move }) =>
      $.evolve({ failed: false }).run(UnplanMove.make({ competition: $.props.competition, league: $.props.league, move })),
    SavedPlanForm: ($) => $.evolve({ editing: null }),
    RequestedClosePlanForm: ($) => $.evolve({ editing: null }),
    SucceededUnplan: ($) => $.evolve({ failed: false }),
    FailedUnplan: ($) => $.evolve({ failed: true }),
  },
  view: (h, model) => {
    const plan = AsyncResult.isSuccess(h.queries.plans) ? h.queries.plans.value : undefined;
    const { player } = h.props;
    const yours = player !== undefined && AsyncResult.isSuccess(h.queries.roster) && h.queries.roster.value.some((p) => p.player_id === player.id);
    const as = player === undefined ? undefined : yours ? "drop" : player.open ? "add" : undefined;

    // A drawer's player neither yours nor to be had has nothing to plan: an empty box that takes no room.
    if (player !== undefined && as === undefined) return h.div.class("contents");

    const moves = (plan?.moves ?? []).filter((m) => !player || m.add_id === player.id || m.drop_id === player.id);
    const editing = moves.find((m) => m.move_id === model.editing);

    const fresh: PlanDraft = {
      day: new Date().toISOString().slice(0, 10),
      drop_id: as === "drop" && player ? player.id : "",
      drop_name: as === "drop" && player ? player.name : "",
      add_id: as === "add" && player ? player.id : "",
      add_name: as === "add" && player ? player.name : "",
      returning: "",
    };

    return ListCard(h, {
      title: "Planned",
      aside: [
        h.span.class("flex items-center gap-2").children(
          h.span(model.failed ? "Not removed: try again" : moves.length ? `${moves.length} planned` : "None planned"),
          model.editing === null &&
            IconButton(h, {
              key: "plan",
              props: { label: player ? `Plan a move with ${player.name}` : "Plan a move", icon: "plus" },
              onEmit: { Clicked: () => PlannedMovesMessage.ClickedPlan() },
            }),
        ),
      ],
      children: [
        plan !== undefined &&
          model.editing !== null &&
          PlanForm(h, {
            key: model.editing || "new",
            props: {
              competition: h.props.competition,
              league: h.props.league,
              kind: plan.move,
              move: editing ? editing.move_id : "",
              initial: editing ? draftOf(editing) : fresh,
            },
            onEmit: {
              Saved: () => PlannedMovesMessage.SavedPlanForm(),
              RequestedClose: () => PlannedMovesMessage.RequestedClosePlanForm(),
            },
            fallback: () => Loading(h, { lines: 2 }),
          }),
        ...moves.map((move) =>
          ListRow(h)
            .key(move.move_id)
            .children(
              Label(h, { class: "w-24 shrink-0" }).children(dayLabel(move.day)),
              h.span
                .class("min-w-0 flex-1 truncate")
                .children(
                  h.span.class(move.void ? "font-medium text-muted-foreground line-through" : "font-medium").children(title(move)),
                  move.done
                    ? h.span.class("text-muted-foreground").children(` — done ${dayMonth(move.done)}`)
                    : move.void
                      ? h.span.class("text-muted-foreground").children(` — void: ${move.void}`)
                      : move.returning && h.span.class("text-muted-foreground").children(` — when ${move.returning} is back`),
                ),
              !move.done &&
                IconButton(h, {
                  key: `edit-${move.move_id}`,
                  props: { label: `Change: ${title(move)}`, icon: "settings", disabled: model.editing === move.move_id },
                  onEmit: { Clicked: () => PlannedMovesMessage.ClickedEdit({ move: move.move_id }) },
                }),
              IconButton(h, {
                key: `remove-${move.move_id}`,
                props: { label: `Forget: ${title(move)}`, icon: "x", disabled: h.isRunning(UnplanMove) },
                onEmit: { Clicked: () => PlannedMovesMessage.ClickedRemove({ move: move.move_id }) },
              }),
            ),
        ),
      ],
    });
  },
});

export const PlannedMoves = PlannedMovesNoDeps.pipe(Component.provide(UnplanMove.layer));

/** "Add Paul Reed, drop Austin Reaves": the move, as an instruction. */
export function title(move: Planned): string {
  const parts = [
    ...(move.add_id ? [`add ${move.add_name || move.add_id}`] : []),
    ...(move.drop_id ? [`drop ${move.drop_name || move.drop_id}`] : []),
  ];

  const said = parts.join(", ");

  return said.charAt(0).toUpperCase() + said.slice(1);
}
