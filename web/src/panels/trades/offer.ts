/**
 * Evaluating an offer received, on the Trades page: the team offering it, who
 * of yours it asks for and who of theirs it gives, picked from both rosters,
 * and the call on it in the same figures as a trade found.
 */
import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Cause, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Button } from "@/components/ui/controls/button";
import { ToggleChip } from "@/components/ui/controls/toggle";
import { Meta } from "@/components/ui/label";
import { ListCard } from "@/components/ui/list";
import { Verdict } from "@/components/ui/verdict";
import { percent, percentPoints, signed } from "@/lib/format";
import { EvaluateOffer, GetCounters } from "@/lib/queries/trades";
import { GetTeamNeeds } from "@/lib/queries/needs";
import { GetRoster, GetTeamRoster, ListTeams } from "@/lib/queries/teams";
import type { Variant } from "@/lib/tone";
import type { Answer, LeagueApi } from "@/lib/queries/cache";
import type { Competition, League, PlayerCard } from "@/lib/types";
import { wire } from "@/lib/wire";
import { Deal, named } from "@/panels/trades/deal";

type OfferVerdict = Answer<LeagueApi["offer"]>;

type CategoryFit = OfferVerdict["fit"][number];

const Asked = Schema.Struct({
  team_id: Schema.String,
  giving_ids: Schema.Array(Schema.String),
  receiving_ids: Schema.Array(Schema.String),
});

const OfferMessage = UiSchema.TaggedEnum({
  ClickedTeam: { team: Schema.String },
  ToggledGive: { id: Schema.String },
  ToggledGet: { id: Schema.String },
  ClickedEvaluate: {},
});

/** Adds `id` where it is missing, drops it where it is there. */
function toggled(ids: readonly string[], id: string): string[] {
  return ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id];
}

export const OfferCard = Html.component({
  name: "OfferCard",
  props: Schema.Struct({ competition: wire<Competition>(), league: wire<League>() }),
  model: Schema.Struct({
    team: Schema.NullOr(Schema.String),
    give: Schema.Array(Schema.String),
    get: Schema.Array(Schema.String),
    asked: Schema.NullOr(Asked),
  }),
  message: OfferMessage,
  queries: {
    teams: {
      query: ListTeams,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id }),
    },
    mine: {
      query: GetRoster,
      args: ({ props, model }) =>
        model.team === null ? undefined : { competition: props.competition.key, league: props.league.league_id },
    },
    theirs: {
      query: GetTeamRoster,
      args: ({ props, model }) =>
        model.team === null
          ? undefined
          : { competition: props.competition.key, league: props.league.league_id, team: model.team },
    },
    verdict: {
      query: EvaluateOffer,
      args: ({ props, model }) =>
        model.asked === null
          ? undefined
          : { competition: props.competition.key, league: props.league.league_id, ...model.asked },
    },
    needs: {
      query: GetTeamNeeds,
      args: ({ props, model }) =>
        model.asked === null || !props.competition.reads_needs
          ? undefined
          : { competition: props.competition.key, league: props.league.league_id },
    },
    counters: {
      query: GetCounters,
      args: ({ props, model }) =>
        model.asked === null || !props.competition.counters_offers
          ? undefined
          : { competition: props.competition.key, league: props.league.league_id, ...model.asked },
    },
  },
}).make({
  init: () => ({ team: null, give: [], get: [], asked: null }),
  update: {
    // Another team's offer is another offer: its players and its call start over.
    ClickedTeam: ($, { team }) => $.evolve({ team, give: [], get: [], asked: null }),
    ToggledGive: ($, { id }) => $.evolve({ give: (ids) => toggled(ids, id), asked: null }),
    ToggledGet: ($, { id }) => $.evolve({ get: (ids) => toggled(ids, id), asked: null }),
    ClickedEvaluate: ($) => {
      const { team, give, get } = $.model;

      return $.evolve({ asked: team === null ? null : { team_id: team, giving_ids: give, receiving_ids: get } });
    },
  },
  view: (h, model) => {
    const teams = AsyncResult.isSuccess(h.queries.teams) ? h.queries.teams.value.filter((t) => !t.is_mine) : [];
    const mine = AsyncResult.isSuccess(h.queries.mine) ? h.queries.mine.value : [];
    const theirs = AsyncResult.isSuccess(h.queries.theirs) ? h.queries.theirs.value : [];
    const result = h.queries.verdict;
    const verdict = AsyncResult.isSuccess(result) ? result.value : null;
    const ready = model.team !== null && model.give.length > 0 && model.get.length > 0;

    return ListCard(h, {
      title: "Evaluate an offer",
      loading: AsyncResult.isInitial(h.queries.teams),
      error: AsyncResult.isFailure(h.queries.teams) ? Cause.squash(h.queries.teams.cause) : null,
      children: [
        h.div.class("flex flex-col gap-3 p-4").children(
          h.div.class("flex flex-wrap gap-1.5").children(
            teams.map((t) =>
              ToggleChip(h, { pressed: t.team_id === model.team, onClick: OfferMessage.ClickedTeam({ team: t.team_id }), group: "offer-team" })
                .key(t.team_id)
                .children(h.span.class("max-w-[14rem] truncate").children(t.name)),
            ),
          ),
          model.team !== null &&
            h.div.class("grid gap-3 sm:grid-cols-2").children(
              Side(h, { key: "give", title: "You give", players: mine, picked: model.give, pick: (id) => OfferMessage.ToggledGive({ id }) }),
              Side(h, { key: "get", title: "You get", players: theirs, picked: model.get, pick: (id) => OfferMessage.ToggledGet({ id }) }),
            ),
          ready &&
            Button(h, { variant: "primary", class: "self-start" })
              .on("click", OfferMessage.ClickedEvaluate())
              .children("Evaluate"),
          AsyncResult.isWaiting(result) && model.asked !== null && Meta(h).children("pricing the season…"),
          AsyncResult.isFailure(result) && Meta(h, { class: "text-warn" }).children(String(Cause.squash(result.cause))),
          verdict && Called(h, verdict),
          verdict &&
            model.asked !== null &&
            Deal(h, {
              verdict,
              players: [
                ...mine.filter((p) => model.asked?.giving_ids.includes(p.player_id)),
                ...theirs.filter((p) => model.asked?.receiving_ids.includes(p.player_id)),
              ],
              needs: AsyncResult.isSuccess(h.queries.needs) ? h.queries.needs.value : [],
            }),
          verdict && AsyncResult.isWaiting(h.queries.counters) && Meta(h).children("finding counters…"),
          verdict && AsyncResult.isSuccess(h.queries.counters) && CounterList(h, h.queries.counters.value),
        ),
      ],
    });
  },
});

/** One side of the offer: every player on that roster, a chip each, the picked ones pressed. */
function Side<M>(
  h: Html.H<M>,
  {
    key,
    title,
    players,
    picked,
    pick,
  }: { key: string; title: string; players: readonly PlayerCard[]; picked: readonly string[]; pick: (id: string) => M },
) {
  return h.div
    .key(key)
    .class("flex flex-col gap-1.5")
    .children(
      Meta(h).children(title),
      h.div.class("flex flex-wrap gap-1").children(
        players.map((p) =>
          ToggleChip(h, { pressed: picked.includes(p.player_id), onClick: pick(p.player_id), class: "h-7 px-2 text-[12px]" })
            .key(p.player_id)
            .children(named(p)),
        ),
      ),
    );
}

const CALLS: Record<OfferVerdict["call"], { label: string; variant: Variant }> = {
  accept: { label: "Accept", variant: "ok" },
  close: { label: "Close", variant: "muted" },
  decline: { label: "Decline", variant: "warn" },
};

/** The call, the figures behind it, the categories it moves and any untouchable it asks for. */
function Called<M>(h: Html.H<M>, verdict: OfferVerdict) {
  const { label, variant } = CALLS[verdict.call];

  return h.div.class("flex flex-col gap-2").children(
    Verdict(h, { label, variant, reason: reason(verdict) }),
    verdict.untouchable.length > 0 &&
      Meta(h, { class: "text-warn" }).children(`Untouchable: ${verdict.untouchable.join(", ")}`),
    verdict.fit.length > 0 &&
      h.div.class("flex flex-wrap gap-x-3 gap-y-1 text-[12.5px] tabular-nums").children(verdict.fit.map((f) => Fit(h, f))),
  );
}

/** What the offer does for you, in the figures a trade found is read on: odds, the season left, the playoffs. */
export function reason(verdict: OfferVerdict): string {
  const { idea, measure } = verdict;
  const unit = measure === "categories" ? "cats" : "pts";
  const digits = measure === "categories" ? 2 : 1;

  const parts = [
    `odds ${percentPoints(idea.playoffs_change)} to ${percent(idea.playoffs)}`,
    `${signed(idea.points, digits)} ${unit}/wk now`,
    idea.playoff_points != null && `${signed(idea.playoff_points, digits)} ${unit}/wk playoffs`,
    `${signed(idea.total, digits)} ${unit} rest of season`,
    `${idea.team} ${signed(idea.their_points, digits)} ${unit}/wk`,
  ];

  return parts.filter(Boolean).join(" · ");
}

/** One category: how often you take it now, and the move, signed so it reads without the tint. */
function Fit<M>(h: Html.H<M>, fit: CategoryFit) {
  const moved = fit.change * 100;

  return h.span
    .key(fit.name)
    .children(
      h.span.class("font-medium").children(fit.name),
      ` ${percent(fit.before)} `,
      h.span.class(moved >= 1 ? "text-ok" : moved <= -1 ? "text-warn" : "text-muted-foreground").children(percentPoints(fit.change)),
    );
}

type Counters = Answer<LeagueApi["counters"]>;

/** The counters worth sending back, a line each: who moves, what it does for you, and the pitch to them. */
function CounterList<M>(h: Html.H<M>, found: Counters) {
  if (found.counters.length === 0) return Meta(h).children("No counter worth sending.");

  return h.div.class("flex flex-col gap-1.5").children(
    Meta(h).children("Counters"),
    found.counters.map(({ idea, pitch }) =>
      h.div
        .key(`${idea.giving_ids.join()}-${idea.receiving_ids.join()}`)
        .class("flex flex-col rounded-md bg-muted px-2.5 py-1.5 text-[12.5px]")
        .children(
          h.span.children(`Give ${idea.giving.join(", ")} · get ${idea.receiving.join(", ")}`),
          Meta(h, { class: "tabular-nums" }).children(gained(idea, found)),
          pitch.length > 0 && Meta(h).children(pitch.join(" · ")),
        ),
    ),
  );
}

/** What a counter does for you, on the figure the list is ranked by first. */
export function gained(idea: Counters["counters"][number]["idea"], found: Counters): string {
  const unit = found.measure === "categories" ? "cats" : "pts";
  const digits = found.measure === "categories" ? 2 : 1;
  const odds = `odds ${percentPoints(idea.playoffs_change)}`;
  const total = `${signed(idea.total, digits)} ${unit} rest of season`;

  return found.ranked_by === "total" ? `${total} · ${odds}` : `${odds} · ${total}`;
}
