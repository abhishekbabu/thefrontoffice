import { Html } from "@effect/ui/html";
import { Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { LeagueHeader } from "@/components/league/page-header";
import { PlayersModes } from "@/components/league/players/modes";
import { Card, CardHeader } from "@/components/ui/card";
import { Meta } from "@/components/ui/label";
import { Disclosure } from "@/components/ui/overlays/disclosure";
import { Hint } from "@/components/ui/overlays/hint";
import { Empty, QueryState } from "@/components/ui/state";
import { Table, Td, Th } from "@/components/ui/table";
import { GetPlanner, type MovePlan } from "@/lib/queries/planner";
import { AppRoute } from "@/lib/route";
import { toneText } from "@/lib/tone";
import type { Competition, League } from "@/lib/types";
import { cn } from "@/lib/utils";
import { wire } from "@/lib/wire";
import { allowanceText, budgetLine, headline, moveText, optionLine, signed } from "@/panels/planner/lines";
import { adds, expectedHead, nowLabel } from "@/panels/planner/words";

/**
 * The moves worth making over the periods ahead, Players' fourth mode where a competition plans them
 * (`plans_moves`): the answer first — what the plan gains over making none — then a line a period
 * (move · free moves · chip · expected points), and making every move now and the runners-up behind
 * "Compare". The search is the server's; this only lays it out.
 */
export const PlannerPanel = Html.component({
  name: "PlannerPanel",
  props: Schema.Struct({ competition: wire<Competition>(), league: wire<League>(), route: AppRoute }),
  model: Schema.Null,
  message: Schema.Never,
  queries: {
    plan: {
      query: GetPlanner,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id }),
    },
  },
}).make({
  init: () => null,
  update: ($) => $.model,
  view: (h) => {
    const { competition, league } = h.props;
    const plan = Option.getOrUndefined(AsyncResult.value(h.queries.plan));

    return h.div.class("contents").children(
      LeagueHeader(h, { competition, league }),
      h.div.class("px-5 pt-4 max-md:px-4").children(
        PlayersModes(h, {
          competition: competition.key,
          league: league.league_id,
          current: "planner",
          grid: competition.draws_grid,
          planner: true,
          trends: competition.reads_trends,
        }),
      ),
      QueryState(h, h.queries.plan, { lines: 6 }),
      plan !== undefined && !plan.span && Empty(h, { title: "Nothing left to plan" }),
      plan !== undefined && plan.span && h.div.class("flex flex-col gap-4 p-5 max-md:p-4").children(Plan(h, plan)),
    );
  },
});

/** The plan's card: what it gains, a line a period, then the options it beat. */
function Plan<M>(h: Html.H<M>, plan: MovePlan) {
  const compared = [
    ...(plan.now ? [{ label: nowLabel(plan), option: plan.now }] : []),
    ...plan.alternatives.map((option, i) => ({ label: `Option ${i + 2}`, option })),
  ];

  return Card(h).children(
    CardHeader(h).children(
      h.span.class("shrink-0 whitespace-nowrap").children(`Plan ${plan.span}`),
      h.span.class("min-w-0 truncate").children(budgetLine(plan)),
    ),
    h.div.class("flex flex-col gap-0.5 px-4 py-3").children(
      h.p
        .class(cn("font-display text-[19px] font-semibold tracking-tight tabular-nums", toneText(plan.best.gain > 0 ? "good" : "neutral")))
        .children(headline(plan)),
      plan.now && Meta(h, { as: "p" }).children(`${nowLabel(plan)} ${signed(plan.now.gain)}`),
    ),
    Steps(h, plan),
    compared.length > 0 &&
      Disclosure(h, {
        summary: [`Compare (${compared.length})`],
        children: [
          h.ul.class("flex flex-col pb-1").children(
            compared.map(({ label, option }) =>
              h.li
                .key(label)
                .class("flex items-baseline gap-3 px-4 py-1.5 text-[12.5px]")
                .children(
                  Meta(h, { class: "w-24 shrink-0" }).children(label),
                  h.span
                    .class("min-w-0 flex-1 truncate text-muted-foreground")
                    .children(
                      Hint(h, { key: `hint-${label}`, props: { label: optionLine(option), class: "max-w-full truncate" }, slots: { content: optionLine(option) } }),
                    ),
                  h.span.class("shrink-0 font-mono tabular-nums").children(signed(option.gain)),
                ),
            ),
          ),
        ],
      }),
  );
}

/**
 * A line a period: the move made (or the free one kept), the free moves spent, the boost, and what it expects.
 * Headed in the league's words, read off the plan: its periods' label ("GW"), its allowance (free transfers or adds);
 * the boost column only where the league has any.
 */
function Steps<M>(h: Html.H<M>, plan: MovePlan) {
  const steps = plan.best.steps;
  const period = (steps[0]?.label ?? "").replace(/\s*\d+$/, "");
  const allowance = adds(plan) ? "Adds" : "FT";
  const boosts = steps.some((step) => step.boost) || plan.budget.some((budget) => budget.kind === "chips");
  const cell = "px-3 max-md:px-2";

  return Table(h).children(
    h.thead.children(
      h.tr.children(
        Th(h, cell).children(period),
        Th(h, cn("w-full", cell)).children("Move"),
        Th(h, cell).children(allowance),
        boosts && Th(h, cell).children("Chip"),
        Th(h, cn("text-right", cell)).children(expectedHead(plan)),
      ),
    ),
    h.tbody.children(
      steps.map((step) =>
        h.tr
          .key(String(step.period))
          .children(
            Td(h, cn("whitespace-nowrap font-mono text-[12px]", cell)).children(step.label),
            Td(h, cn("max-w-0", cell)).children(
              step.moves.length
                ? Hint(h, {
                    key: `move-${step.period}`,
                    props: { label: moveText(step), class: "block max-w-full truncate" },
                    slots: { content: moveText(step) },
                  })
                : h.span.class("text-muted-foreground").children(moveText(step)),
            ),
            Td(h, cn("whitespace-nowrap font-mono text-[12px]", cell)).children(allowanceText(step)),
            boosts && Td(h, cn("whitespace-nowrap", cell)).children(step.boost || "—"),
            Td(h, cn("text-right font-mono", cell)).children(step.expected.toFixed(1)),
          ),
      ),
    ),
  );
}
