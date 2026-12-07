/**
 * A category league's build: the categories you give up, which every ranking
 * of the wire and the trades then weighs at nothing.
 *
 * Opens on the answer — the build your roster already fits, and what it
 * wins a week — then the next two, one line each, a chip per category to
 * punt it, and what the chosen build changes: a free agent up the wire, a
 * player whose value rests on what it gives up. Renders nothing in a points
 * league, whose plan has no categories.
 */
import { Command, Component, UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Effect, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Card, CardHeader } from "@/components/ui/card";
import { ToggleChip } from "@/components/ui/controls/toggle";
import { Meta } from "@/components/ui/label";
import { ListHeading, ListRow } from "@/components/ui/list";
import { Busy } from "@/components/ui/state";
import { ApiError, api } from "@/lib/api";
import { GetBuild, GetBuildBuy } from "@/lib/queries/builds";
import { fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";
import { GetFreeAgents } from "@/lib/queries/free-agents";
import { EvaluateOffer, GetCounters, GetShop, GetTrades } from "@/lib/queries/trades";
import { wire } from "@/lib/wire";

type BuildPlan = Answer<LeagueApi["build"]>;

const BuildCardMessage = UiSchema.TaggedEnum({
  ClickedCategory: { name: Schema.String },
  ClickedFit: { punted: Schema.Array(Schema.String) },
  /** The plan under the build chosen, as the server answered. */
  SucceededChoose: { plan: wire<Answer<LeagueApi["chooseBuild"]>>() },
  FailedChoose: { message: Schema.String },
});

/** Keeps a build for the league; the wire and the trades are asked again under it. */
class ChooseBuild extends Command.Service<ChooseBuild>()("league/ChooseBuild", {
  args: { competition: Schema.String, league: Schema.String, punted: Schema.Array(Schema.String) },
  success: BuildCardMessage,
  writes: (success, { competition, league }) =>
    success._tag === "SucceededChoose" ? [GetBuild.set({ competition, league }, success.plan)] : [],
  invalidates: ({ competition, league }) => [
    GetBuild.entry({ competition, league }),
    GetBuildBuy.entry({ competition, league }),
    GetFreeAgents,
    GetTrades,
    GetShop,
    EvaluateOffer,
    GetCounters,
  ],
}) {
  static readonly layer = this.toLayer(({ competition, league, punted }) =>
    fetching(() => api.league(competition, league).chooseBuild({ punted: [...punted] })).pipe(
      Effect.match({
        onSuccess: (plan) => BuildCardMessage.SucceededChoose({ plan }),
        onFailure: (error: ApiError) => BuildCardMessage.FailedChoose({ message: error.message }),
      }),
    ),
  );
}

const BuildCardNoDeps = Html.component({
  name: "BuildCard",
  props: Schema.Struct({ competition: Schema.String, league: Schema.String }),
  model: Schema.Struct({ failed: Schema.String }),
  message: BuildCardMessage,
  queries: {
    plan: { query: GetBuild, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
    buy: { query: GetBuildBuy, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
  },
  restore: false,
}).make({
  init: () => ({ failed: "" }),
  update: {
    ClickedCategory: ($, { name }) => {
      const plan = AsyncResult.isSuccess($.queries.plan) ? $.queries.plan.value : null;

      if (plan === null) return $;

      return $.evolve({ failed: "" }).run(
        ChooseBuild.make({ competition: $.props.competition, league: $.props.league, punted: toggled(plan, name) }),
      );
    },
    ClickedFit: ($, { punted }) =>
      $.evolve({ failed: "" }).run(ChooseBuild.make({ competition: $.props.competition, league: $.props.league, punted })),
    SucceededChoose: ($) => $.evolve({ failed: "" }),
    FailedChoose: ($, { message }) => $.evolve({ failed: message }),
  },
  view: (h, model) => {
    const result = h.queries.plan;
    const plan = AsyncResult.isSuccess(result) ? result.value : null;

    if (plan === null || plan.categories.length === 0) return h.div.class("contents");

    const [best, ...others] = plan.fits;
    const chosen = plan.build.punted ?? [];
    const saving = h.isRunning(ChooseBuild);
    // The buy arrives on its own, a trade search being seconds; the rest of the card does not wait on it.
    const buys = chosen.length && AsyncResult.isSuccess(h.queries.buy) ? h.queries.buy.value.buys : [];
    const changes = [...plan.changes, ...buys];

    return Card(h).children(
      CardHeader(h).children(
        h.span("Build"),
        saving ? Busy(h).children("saving…") : plan.source === "season" && h.span("from the season so far"),
      ),
      best &&
        h.div.class("flex flex-wrap items-baseline gap-x-3 gap-y-1 px-4 pt-3").children(
          h.p.class("text-[14px] font-semibold").children(`Your team fits ${named(best.punted)}`),
          Meta(h).children(`wins ${best.wins.toFixed(1)} of ${best.kept} a week`),
          !same(best.punted, chosen) &&
            h.button
              .attrs({ type: "button", class: "text-[12.5px] underline underline-offset-2 max-md:min-h-11 max-md:min-w-11" })
              .on("click", BuildCardMessage.ClickedFit({ punted: best.punted }))
              .on("keydown", () => undefined)
              .children("Use it"),
        ),
      others.length > 0 &&
        h.div.class("flex flex-col pt-2").children(
          others.map((fit) =>
            ListRow(h, { onClick: BuildCardMessage.ClickedFit({ punted: fit.punted }), current: same(fit.punted, chosen) })
              .key(fit.punted.join("+") || "none")
              .children(
                h.span.class("flex-1").children(cap(named(fit.punted))),
                Meta(h).children(`${fit.wins.toFixed(1)} of ${fit.kept}`),
              ),
          ),
        ),
      h.div.class("flex flex-col gap-2 px-4 py-3").children(
        Meta(h).children(chosen.length ? `Applied: ${named(chosen)} · tap to change` : "Tap a category to punt it"),
        h.div.attrs({ class: "flex flex-wrap gap-2", role: "group", "aria-label": "Categories punted" }).children(
          plan.categories.map((name) =>
            ToggleChip(h, { pressed: chosen.includes(name), onClick: BuildCardMessage.ClickedCategory({ name }) })
              .key(name)
              .attr("aria-label", chosen.includes(name) ? `${name}: punted` : `${name}: kept`)
              .children(name),
          ),
        ),
        model.failed && h.p.attrs({ class: "text-[12.5px] text-destructive", role: "alert" }).children(`Not saved: ${model.failed}`),
      ),
      changes.length > 0 &&
        h.div.class("flex flex-col").children(
          ListHeading(h).children(`Under ${named(chosen)}`),
          changes.map((change) =>
          ListRow(h)
            .key(`${change.kind}-${change.player_id}`)
            .children(
              h.span
                .class("min-w-10 shrink-0 whitespace-nowrap font-mono text-[11px] uppercase text-muted-foreground")
                .children(KINDS[change.kind]),
              h.span.class("flex-1 truncate").children(change.name),
              Meta(h).children(said(change)),
            ),
          ),
        ),
    );
  },
});

export const BuildCard = BuildCardNoDeps.pipe(Component.provide(ChooseBuild.layer));

/** A build as it is said: 'punt FG% + AST', or 'no punt'. */
export function named(punted: readonly string[]): string {
  return punted.length ? `punt ${punted.join(" + ")}` : "no punt";
}

/** Each change as its row names it: one of yours to drop, while trades are closed, is only a candidate. */
const KINDS: Record<BuildPlan["changes"][number]["kind"], string> = {
  add: "add",
  sell: "sell",
  drop: "drop candidate",
  buy: "buy",
};

/** What a change does, after the player: an add's climb, a sell's lost categories, a buy's team and who it gives. */
function said(change: BuildPlan["changes"][number]): string {
  if (change.kind === "add") return climbed(change);

  if (change.kind === "buy") return `from ${change.team} for ${change.gives}`;

  return `${change.categories.join(", ")} lost`;
}

/** An add's climb, with the first two needs he helps: '↑ 18 · 3PTM, ST'. */
function climbed(change: BuildPlan["changes"][number]): string {
  const helps = change.categories.slice(0, 2).join(", ");

  return helps ? `↑ ${change.places} · ${helps}` : `↑ ${change.places}`;
}

function cap(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function same(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && a.every((name) => b.includes(name));
}

/** The chosen build with `name` punted or kept again, in the league's order of categories. */
export function toggled(plan: BuildPlan, name: string): string[] {
  const punted = new Set(plan.build.punted ?? []);

  if (punted.has(name)) punted.delete(name);
  else punted.add(name);

  return plan.categories.filter((category) => punted.has(category));
}
