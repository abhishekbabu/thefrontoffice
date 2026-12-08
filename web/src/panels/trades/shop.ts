/**
 * Shopping one of your players, on the Trades page: who he could fetch, from
 * which team, and the call each would get as an offer. Opens on your strongest
 * sell-high, or on whoever the address names (`?shop=<id>`, the drawer's "Shop
 * him"), with one team where the address names one (`?team=<id>`, a row of the
 * needs map).
 */
import { Command, Router, UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Cause, Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Acceptance } from "@/components/league/trades/acceptance";
import { Badge } from "@/components/ui/badge";
import { IconButton } from "@/components/ui/controls/icon-button";
import { Select } from "@/components/ui/controls/select";
import { Meta } from "@/components/ui/label";
import { ListCard, ListRow } from "@/components/ui/list";
import { Busy, CardNote } from "@/components/ui/state";
import { traded, type Comparing } from "@/lib/comparing";
import { percent, percentPoints } from "@/lib/format";
import type { Answer, LeagueApi } from "@/lib/queries/cache";
import { GetRoster, ListTeams } from "@/lib/queries/teams";
import { GetShop } from "@/lib/queries/trades";
import { AppRoute } from "@/lib/route";
import type { Variant } from "@/lib/tone";
import type { Competition, League, PlayerCard } from "@/lib/types";
import { wire } from "@/lib/wire";
import { named } from "@/panels/trades/deal";
import { CLOSED, TradesClosed, closedIn } from "@/panels/trades/window";

type Shopping = Answer<LeagueApi["shop"]>;

type Target = Shopping["targets"][number];

/** Who and which team the address asks to shop, where the route carries them. */
export function shopAsked(route: AppRoute): { player: string | undefined; team: string | undefined } {
  return route._tag === "Competition" || route._tag === "League" || route._tag === "View"
    ? { player: route.search.shop, team: route.search.team }
    : { player: undefined, team: undefined };
}

/** The player of yours whose price runs furthest over his season, of those called sell-high; none where nobody is. */
export function strongestSellHigh(roster: readonly PlayerCard[]): PlayerCard | undefined {
  const over = (card: PlayerCard) => {
    const market = card.market;

    return market ? (market.recent - market.season) / Math.max(Math.abs(market.season), 1) : 0;
  };

  return roster
    .filter((card) => card.market?.call === "sell_high")
    .reduce<PlayerCard | undefined>((best, card) => (best === undefined || over(card) > over(best) ? card : best), undefined);
}

export const ShopEvents = UiSchema.TaggedEnum({ RequestedCompare: { comparing: wire<Comparing>() } });

const ShopMessage = UiSchema.TaggedEnum({
  PickedPlayer: { value: Schema.String },
  ClickedClearTeam: {},
  ClickedTarget: { comparing: wire<Comparing>() },
});

export const ShopCard = Html.component({
  name: "ShopCard",
  props: Schema.Struct({ competition: wire<Competition>(), league: wire<League>(), route: AppRoute }),
  model: Schema.Null,
  message: ShopMessage,
  events: ShopEvents,
  queries: {
    mine: {
      query: GetRoster,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id }),
    },
    teams: {
      query: ListTeams,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id }),
    },
    shop: {
      query: GetShop,
      dropPrevious: true,
      args: ({ props, queries }) => {
        const player = shopped(props.route, queries.mine);

        return player === undefined
          ? undefined
          : {
              competition: props.competition.key,
              league: props.league.league_id,
              player_id: player,
              team_id: shopAsked(props.route).team ?? null,
            };
      },
    },
  },
  restore: false,
}).make({
  init: () => null,
  update: {
    PickedPlayer: ($, { value }) =>
      $.run(
        Router.PatchSearch.make({
          route: $.props.route,
          patch: { shop: value || undefined },
          history: "replace",
          scroll: false,
        }).pipe(Command.asNoop),
      ),
    ClickedClearTeam: ($) =>
      $.run(
        Router.PatchSearch.make({ route: $.props.route, patch: { team: undefined }, history: "replace", scroll: false }).pipe(
          Command.asNoop,
        ),
      ),
    ClickedTarget: ($, { comparing }) => $.emit(ShopEvents.RequestedCompare({ comparing })),
  },
  view: (h) => {
    const mine = AsyncResult.isSuccess(h.queries.mine) ? h.queries.mine.value : [];
    const player = shopped(h.props.route, h.queries.mine);
    const card = mine.find((p) => p.player_id === player);
    const team = shopAsked(h.props.route).team;

    const teamName = AsyncResult.isSuccess(h.queries.teams)
      ? h.queries.teams.value.find((t) => t.team_id === team && !t.is_mine)?.name
      : undefined;

    const result = h.queries.shop;
    const shop = Option.getOrUndefined(AsyncResult.value(result));

    return ListCard(h, {
      title: "Shop a player",
      aside:
        AsyncResult.isWaiting(result) || (player !== undefined && AsyncResult.isInitial(result))
          ? [Busy(h).children("pricing…")]
          : undefined,
      loading: AsyncResult.isInitial(h.queries.mine),
      error: AsyncResult.isFailure(h.queries.mine) ? Cause.squash(h.queries.mine.cause) : null,
      children: [
        h.div.class("flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3").children(
          Select(h, {
            label: "Player to shop",
            value: player ?? "",
            choices: mine.map((p) => ({ value: p.player_id, label: named(p) })),
            empty: player === undefined ? "Pick one of yours" : undefined,
            onPick: (value) => ShopMessage.PickedPlayer({ value }),
            class: "max-w-full",
          }),
          card?.market && Meta(h).children(`${card.market.label} · ${card.market.reasons}`),
          team !== undefined &&
            teamName !== undefined &&
            h.span.class("flex items-center gap-1 text-[13px]").children(
              `with ${teamName}`,
              IconButton(h, {
                key: "any-team",
                props: { icon: "x", label: "Any team", variant: "ghost" },
                onEmit: { Clicked: () => ShopMessage.ClickedClearTeam() },
              }),
            ),
        ),
        // A page left open past the deadline says so as the page would, not as a failure.
        closedIn(result)
          ? h.div.class("px-3 py-3").children(TradesClosed(h, CLOSED))
          : AsyncResult.isFailure(result) && CardNote(h).class("text-warn").children(String(Cause.squash(result.cause))),
        shop?.untouchable && CardNote(h).children("🔒 Untouchable: not shopped."),
        shop !== undefined &&
          !shop.untouchable &&
          shop.targets.length === 0 &&
          CardNote(h).children("No trade giving him that both sides gain on."),
        ...(shop?.targets.map((target) =>
          TargetRow(h, { target, shop, onOpen: (comparing) => ShopMessage.ClickedTarget({ comparing }) }),
        ) ?? []),
      ],
    });
  },
});

/** The player shopped: the one the address names, else your strongest sell-high once your roster is in. */
function shopped(route: AppRoute, mine: AsyncResult.AsyncResult<readonly PlayerCard[], unknown>): string | undefined {
  const asked = shopAsked(route).player;

  if (asked !== undefined) return asked;

  return AsyncResult.isSuccess(mine) ? strongestSellHigh(mine.value)?.player_id : undefined;
}

const CALLS: Record<Target["call"], { label: string; variant: Variant }> = {
  accept: { label: "Accept", variant: "ok" },
  close: { label: "Close", variant: "muted" },
  decline: { label: "Decline", variant: "warn" },
};

/** "AST +5.0 pts, ST +2.1 pts": the categories a trade lifts for you by a point or more, most first. */
export function lifts(target: Target): string {
  return target.fit
    .filter((f) => f.change >= 0.01)
    .sort((a, b) => b.change - a.change)
    .slice(0, 3)
    .map((f) => `${f.name} ${percentPoints(f.change)}`)
    .join(", ");
}

/** One target: the call, who you get and from whom, what it lifts, and your odds after; opens both sides. */
function TargetRow<M>(
  h: Html.H<M>,
  { target, shop, onOpen }: { target: Target; shop: Shopping; onOpen: (comparing: Comparing) => M },
) {
  const { idea } = target;
  const { label, variant } = CALLS[target.call];
  const open = traded(idea, onOpen);
  const lifted = shop.measure === "categories" ? lifts(target) : "";

  return ListRow(h, { onClick: open?.() })
    .key(`${idea.team_id}-${idea.receiving_ids.join()}`)
    .class("flex-wrap items-center")
    .children(
      Badge(h, { variant, appearance: "status" }).children(label),
      Acceptance(h, { key: `${idea.team_id}-${idea.receiving_ids.join()}`, idea }),
      h.span.class("min-w-0 flex-1").children(
        h.span.class("font-medium").children(idea.receiving.join(", ")),
        ` · ${idea.team}`,
        idea.giving.length > 1 &&
          Meta(h).children(` with ${idea.giving.filter((_, i) => idea.giving_ids[i] !== shop.player_id).join(", ")}`),
        (lifted || target.pitch.length > 0) &&
          Meta(h, { as: "div" }).children([lifted, ...target.pitch].filter(Boolean).join(" · ")),
      ),
      h.span
        .class("shrink-0 text-right tabular-nums")
        .children(
          h.span.class(idea.playoffs_change >= 0.005 ? "text-ok" : idea.playoffs_change <= -0.005 ? "text-warn" : "").children(
            `odds ${percentPoints(idea.playoffs_change)}`,
          ),
          Meta(h, { as: "div" }).children(`to ${percent(idea.playoffs)}`),
        ),
    );
}
