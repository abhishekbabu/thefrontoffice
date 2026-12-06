/**
 * The form a move is planned with, or a planned move changed: its day, who comes in
 * (found by name, as a comparison finds him) and who goes (one of your roster).
 * Worded in the competition's own move: an add and a drop, or a transfer in and out.
 */
import { Command, Component, UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Effect, Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { playerName } from "@/components/league/rosters/roster-table";
import { Button } from "@/components/ui/controls/button";
import { IconButton } from "@/components/ui/controls/icon-button";
import { Input, SearchInput } from "@/components/ui/controls/input";
import { Icon } from "@/components/ui/icon";
import { Label, Meta } from "@/components/ui/label";
import { ListRow } from "@/components/ui/list";
import { ApiError, api } from "@/lib/api";
import { fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";
import { SearchPlayers } from "@/lib/queries/players";
import { GetPlans } from "@/lib/queries/plans";
import { GetRoster } from "@/lib/queries/teams";
import { GetWeek } from "@/lib/queries/week";
import { wire } from "@/lib/wire";

type Plan = Answer<LeagueApi["plans"]>;

/** A move as the form holds it and the server takes it: a day, who goes, who comes, and whose return it waits on. */
export const PlanDraft = Schema.Struct({
  day: Schema.String,
  drop_id: Schema.String,
  drop_name: Schema.String,
  add_id: Schema.String,
  add_name: Schema.String,
  returning: Schema.String,
});

export type PlanDraft = typeof PlanDraft.Type;

const PlanFormMessage = UiSchema.TaggedEnum({
  UpdatedDay: { value: Schema.String },
  UpdatedSearch: { value: Schema.String },
  ClickedFound: { id: Schema.String, name: Schema.String },
  ClickedClearAdd: {},
  PickedDrop: { value: Schema.String },
  ClickedSave: {},
  ClickedCancel: {},
  /** Every planned move after the save, as the server answered. */
  SucceededSavePlan: { now: wire<Plan>() },
  FailedSavePlan: { message: Schema.String },
});

const PlanFormEvents = UiSchema.TaggedEnum({ Saved: {}, RequestedClose: {} });

/** Plans a move, or changes the one planned under `move` where it names one; the answer is every planned move. */
class SavePlan extends Command.Service<SavePlan>()("league/SavePlan", {
  args: { competition: Schema.String, league: Schema.String, move: Schema.String, draft: PlanDraft },
  success: PlanFormMessage,
  writes: (success, { competition, league }) =>
    success._tag === "SucceededSavePlan" ? [GetPlans.set({ competition, league }, success.now)] : [],
  invalidates: ({ competition, league }) => [GetPlans.entry({ competition, league }), GetWeek.entry({ competition, league })],
}) {
  static readonly layer = this.toLayer(({ competition, league, move, draft }) =>
    fetching(() => (move ? api.league(competition, league).replan(move, draft) : api.league(competition, league).plan(draft))).pipe(
      Effect.match({
        onSuccess: (now) => PlanFormMessage.SucceededSavePlan({ now }),
        onFailure: (error: ApiError) => PlanFormMessage.FailedSavePlan({ message: error.message }),
      }),
    ),
  );
}

/** Today, as the server's calendar days are written. */
const today = () => new Date().toISOString().slice(0, 10);

/** The words for the competition's move: an add and a drop, or a transfer in and out. */
export function moveWords(kind: "waiver" | "transfer"): { add: string; drop: string } {
  return kind === "transfer" ? { add: "Transfer in", drop: "Transfer out" } : { add: "Add", drop: "Drop" };
}

const PlanFormNoDeps = Html.component({
  name: "PlanForm",
  props: Schema.Struct({
    competition: Schema.String,
    league: Schema.String,
    kind: Schema.Literals(["waiver", "transfer"]),
    /** The planned move being changed; empty plans a new one. */
    move: Schema.String,
    /** What the form starts from: the move being changed, or who the drawer it opened in is. */
    initial: PlanDraft,
  }),
  model: Schema.Struct({ draft: PlanDraft, search: Schema.String, failed: Schema.String }),
  message: PlanFormMessage,
  events: PlanFormEvents,
  queries: {
    roster: { query: GetRoster, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
    found: {
      query: SearchPlayers,
      args: ({ props, model }) => {
        const search = model.search.trim();

        return search.length >= 2 ? { competition: props.competition, league: props.league, search } : undefined;
      },
      // A list for what was typed before reads as the answer to what is typed now.
      dropPrevious: true,
    },
  },
  restore: false,
}).make({
  init: ($) => ({ draft: $.props.initial, search: "", failed: "" }),
  update: {
    UpdatedDay: ($, { value }) => $.evolve({ draft: (draft) => ({ ...draft, day: value }) }),
    UpdatedSearch: ($, { value }) => $.evolve({ search: value }),
    ClickedFound: ($, { id, name }) => $.evolve({ search: "", draft: (draft) => ({ ...draft, add_id: id, add_name: name }) }),
    ClickedClearAdd: ($) => $.evolve({ draft: (draft) => ({ ...draft, add_id: "", add_name: "" }) }),
    PickedDrop: ($, { value }) => {
      const row = AsyncResult.isSuccess($.queries.roster) ? $.queries.roster.value.find((p) => p.player_id === value) : undefined;

      return $.evolve({ draft: (draft) => ({ ...draft, drop_id: row?.player_id ?? "", drop_name: row ? playerName(row) : "" }) });
    },
    ClickedSave: ($) =>
      $.evolve({ failed: "" }).run(
        SavePlan.make({ competition: $.props.competition, league: $.props.league, move: $.props.move, draft: $.model.draft }),
      ),
    ClickedCancel: ($) => $.emit(PlanFormEvents.RequestedClose()),
    SucceededSavePlan: ($) => $.evolve({ failed: "" }).emit(PlanFormEvents.Saved()),
    FailedSavePlan: ($, { message }) => $.evolve({ failed: message }),
  },
  view: (h, model) => {
    const words = moveWords(h.props.kind);
    const roster = AsyncResult.isSuccess(h.queries.roster) ? h.queries.roster.value : [];
    const yours = new Set(roster.map((p) => p.player_id));
    const found = (Option.getOrUndefined(AsyncResult.value(h.queries.found)) ?? []).filter((p) => !yours.has(p.player_id));
    const { draft } = model;
    const ready = draft.day !== "" && (draft.add_id !== "" || draft.drop_id !== "");

    return h.div.class("flex flex-col gap-3 border-t border-border px-4 py-3 first:border-t-0").children(
      h.label.class("flex items-center gap-3").children(
        Label(h, { class: "w-24 shrink-0" }).children("Day"),
        Input(h, "max-w-48")
          .attrs({ type: "date", min: today(), "aria-label": "Day to make the move" })
          .value(draft.day)
          .on("input", ({ value }) => PlanFormMessage.UpdatedDay({ value })),
      ),
      h.div.class("flex items-center gap-3").children(
        Label(h, { class: "w-24 shrink-0" }).children(words.add),
        draft.add_id
          ? h.span.class("flex min-w-0 flex-1 items-center gap-1").children(
              h.span.class("truncate font-medium").children(draft.add_name || draft.add_id),
              IconButton(h, {
                key: "clear-add",
                props: { label: `Clear: ${words.add.toLowerCase()} ${draft.add_name || draft.add_id}`, icon: "x" },
                onEmit: { Clicked: () => PlanFormMessage.ClickedClearAdd() },
              }),
            )
          : SearchInput(h, "flex-1")
              .attrs({ placeholder: "Nobody: find a player", "aria-label": `${words.add}: find a player` })
              .value(model.search)
              .on("input", ({ value }) => PlanFormMessage.UpdatedSearch({ value })),
      ),
      !draft.add_id &&
        found.length > 0 &&
        h.div.class("flex flex-col").children(
          found.map((p) =>
            ListRow(h, { onClick: PlanFormMessage.ClickedFound({ id: p.player_id, name: p.name }) })
              .key(p.player_id)
              .children(
                Icon(h, "plus", { class: "size-3.5 shrink-0 text-muted-foreground" }),
                h.span.class("min-w-0 flex-1 truncate").children(p.name),
                Meta(h, { class: "shrink-0" }).children(p.detail),
              ),
          ),
        ),
      h.label.class("flex items-center gap-3").children(
        Label(h, { class: "w-24 shrink-0" }).children(words.drop),
        h.select
          .class(
            "h-9 min-w-0 flex-1 rounded-md border border-input bg-background px-2 text-[13px] max-md:h-11 max-md:text-base",
          )
          .attrs({ "aria-label": `${words.drop}: one of yours` })
          .value(draft.drop_id)
          .on("change", ({ value }) => PlanFormMessage.PickedDrop({ value }))
          .children(
            h.option.attrs({ value: "" }).children("Nobody"),
            roster.map((p) => h.option.key(p.player_id).attrs({ value: p.player_id }).children(playerName(p))),
          ),
      ),
      h.div.class("flex flex-wrap items-center justify-end gap-2").children(
        model.failed && h.span.class("mr-auto text-[13px] text-destructive").children(`Not planned: ${model.failed}`),
        Button(h, { variant: "ghost", size: "sm" })
          .on("click", PlanFormMessage.ClickedCancel())
          .children("Cancel"),
        Button(h, { variant: "primary", size: "sm" })
          .disabled(!ready || h.isRunning(SavePlan))
          .on("click", PlanFormMessage.ClickedSave())
          .children(h.props.move ? "Save plan" : "Plan move"),
      ),
    );
  },
});

/** Plan a move for a day, or change one planned; it reports `Saved` once kept, and asks to close on Cancel. */
export const PlanForm = PlanFormNoDeps.pipe(Component.provide(SavePlan.layer));
