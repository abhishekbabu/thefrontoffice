/**
 * "Got an offer?", on the Trades page: one compact form — the team offering,
 * who of theirs it gives and who of yours it asks for, each picked from a
 * list — and the call on it in the same figures as a trade found.
 */
import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Cause, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Acceptance } from "@/components/league/trades/acceptance";
import { Button } from "@/components/ui/controls/button";
import { IconButton } from "@/components/ui/controls/icon-button";
import { Select } from "@/components/ui/controls/select";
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
import { CLOSED, TradesClosed, closedIn } from "@/panels/trades/window";

type OfferVerdict = Answer<LeagueApi["offer"]>;

type CategoryFit = OfferVerdict["fit"][number];

const Asked = Schema.Struct({
  team_id: Schema.String,
  giving_ids: Schema.Array(Schema.String),
  receiving_ids: Schema.Array(Schema.String),
});

const OfferMessage = UiSchema.TaggedEnum({
  PickedTeam: { value: Schema.String },
  PickedGive: { value: Schema.String },
  PickedGet: { value: Schema.String },
  ClickedRemoveGive: { id: Schema.String },
  ClickedRemoveGet: { id: Schema.String },
  ClickedEvaluate: {},
});

/** Adds `id` where it is missing; nothing for the empty choice a list opens on. */
function added(ids: readonly string[], id: string): string[] {
  return id === "" || ids.includes(id) ? [...ids] : [...ids, id];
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
    PickedTeam: ($, { value }) => $.evolve({ team: value || null, give: [], get: [], asked: null }),
    PickedGive: ($, { value }) => $.evolve({ give: (ids) => added(ids, value), asked: null }),
    PickedGet: ($, { value }) => $.evolve({ get: (ids) => added(ids, value), asked: null }),
    ClickedRemoveGive: ($, { id }) => $.evolve({ give: (ids) => ids.filter((i) => i !== id), asked: null }),
    ClickedRemoveGet: ($, { id }) => $.evolve({ get: (ids) => ids.filter((i) => i !== id), asked: null }),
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
      title: "Got an offer?",
      loading: AsyncResult.isInitial(h.queries.teams),
      error: AsyncResult.isFailure(h.queries.teams) ? Cause.squash(h.queries.teams.cause) : null,
      children: [
        h.div.class("flex flex-col gap-3 p-4").children(
          h.div.class("flex flex-wrap items-start gap-2").children(
            Select(h, {
              label: "Team",
              choices: teams.map((t) => ({ value: t.team_id, label: t.name })),
              value: model.team ?? "",
              empty: "Team",
              onPick: (value) => OfferMessage.PickedTeam({ value }),
              class: PICK,
            }),
            model.team !== null &&
              Side(h, {
                key: "get",
                label: "They give",
                players: theirs,
                picked: model.get,
                pick: (value) => OfferMessage.PickedGet({ value }),
                remove: (id) => OfferMessage.ClickedRemoveGet({ id }),
              }),
            model.team !== null &&
              Side(h, {
                key: "give",
                label: "You give",
                players: mine,
                picked: model.give,
                pick: (value) => OfferMessage.PickedGive({ value }),
                remove: (id) => OfferMessage.ClickedRemoveGive({ id }),
              }),
            Button(h, { variant: "primary" })
              .disabled(!ready)
              .on("click", OfferMessage.ClickedEvaluate())
              .children("Verdict"),
          ),
          AsyncResult.isWaiting(result) && model.asked !== null && Meta(h).children("pricing the season…"),
          closedIn(result)
            ? TradesClosed(h, CLOSED)
            : AsyncResult.isFailure(result) && Meta(h, { class: "text-warn" }).children(String(Cause.squash(result.cause))),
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

/** An offer's lists sit side by side on a wide screen and take the row on a phone. */
const PICK = "max-w-[14rem] max-md:max-w-full";

/** One side of the offer: a list to add a player from, and each added one with a control to take him off. */
function Side<M>(
  h: Html.H<M>,
  {
    key,
    label,
    players,
    picked,
    pick,
    remove,
  }: {
    key: string;
    label: string;
    players: readonly PlayerCard[];
    picked: readonly string[];
    pick: (value: string) => M;
    remove: (id: string) => M;
  },
) {
  return h.div
    .key(key)
    .class("flex flex-col gap-1")
    .children(
      Select(h, {
        label,
        choices: players
          .filter((p) => !picked.includes(p.player_id))
          .map((p) => ({ value: p.player_id, label: named(p) })),
        value: "",
        empty: picked.length > 0 ? `${label} +` : label,
        onPick: pick,
        class: PICK,
      }),
      players
        .filter((p) => picked.includes(p.player_id))
        .map((p) =>
          h.span
            .key(p.player_id)
            .class("flex items-center gap-1 text-[12.5px]")
            .children(
              named(p),
              IconButton(h, {
                key: `${key}-${p.player_id}`,
                props: { icon: "x", label: `Take ${named(p)} off` },
                onEmit: { Clicked: () => remove(p.player_id) },
              }),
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
    verdict.idea.acceptance &&
      h.div
        .class("flex items-center gap-2")
        .children(Meta(h).children(`Would ${verdict.idea.team} take it?`), Acceptance(h, { key: "offer", idea: verdict.idea })),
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
    // Their side is the acceptance pill's to say, where the offer was judged for it.
    !idea.acceptance && `${idea.team} ${signed(idea.their_points, digits)} ${unit}/wk`,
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
          h.span
            .class("flex flex-wrap items-center gap-2")
            .children(
              `Give ${idea.giving.join(", ")} · get ${idea.receiving.join(", ")}`,
              Acceptance(h, { key: `counter-${idea.giving_ids.join()}-${idea.receiving_ids.join()}`, idea }),
            ),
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
