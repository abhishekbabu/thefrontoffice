import { Command, Component, UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Effect, Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Budget } from "@/components/league/moves/budget";
import { Drawers, DrawerState, playerDrawer } from "@/components/league/drawers";
import { WatchToggle } from "@/components/league/moves/watch";
import { LeagueHeader } from "@/components/league/page-header";
import { PlayersModes } from "@/components/league/players/modes";
import { BuildApplied, changeAt } from "@/components/league/builds/applied";
import { NeedsPicks, picksOf } from "@/components/league/players/picks";
import { asked, clubOf, NEEDS, type Short, tabsOf } from "@/components/league/players/wire-query";
import { bidFor, POSITION } from "@/components/league/managers/bids";
import { wireRow } from "@/components/league/players/wire-rows";
import { RosterTable } from "@/components/league/rosters/roster-table";
import { Card, CardHeader } from "@/components/ui/card";
import { ChoiceFilter } from "@/components/ui/controls/choice-filter";
import { IconButton } from "@/components/ui/controls/icon-button";
import { SearchInput } from "@/components/ui/controls/input";
import { MARKER, Tabs } from "@/components/ui/controls/tabs";
import { SortState } from "@/components/ui/data-table";
import { ErrorNote } from "@/components/ui/error-note";
import { Meta } from "@/components/ui/label";
import { Busy, Empty, QueryState } from "@/components/ui/state";
import { Verdict } from "@/components/ui/verdict";
import { ApiError, api } from "@/lib/api";
import { GetCapabilities } from "@/lib/queries/app";
import { fetching } from "@/lib/queries/cache";
import { GetFreeAgentCalls, GetFreeAgents } from "@/lib/queries/free-agents";
import { GetManagers } from "@/lib/queries/managers";
import { GetTeamNeeds } from "@/lib/queries/needs";
import { GetWatchlist } from "@/lib/queries/watch";
import { AppRoute, href } from "@/lib/route";
import { pressable } from "@/lib/motion/press";
import { cn } from "@/lib/utils";
import { Icon } from "@/components/ui/icon";
import type { Variant } from "@/lib/tone";
import type { Competition, League, PlayerCall } from "@/lib/types";
import { wire } from "@/lib/wire";

const CALL: Record<PlayerCall["decision"], { label: string; variant: Variant }> = {
  ADD: { label: "Add", variant: "ok" },
  WATCH: { label: "Watch", variant: "warn" },
  PASS: { label: "Pass", variant: "muted" },
};

/** The model's call on one player, under his row — said in words, not only color. */
function CallLine<M>(h: Html.H<M>, call: PlayerCall) {
  const { label, variant } = CALL[call.decision];

  return Verdict(h, {
    label: call.drop ? `${label}, drop ${call.drop}` : label,
    variant,
    reason: call.reason,
    stale: call.stale,
  });
}

/** `kept` with each call in `made` in place of any earlier one on the same player. */
export function withCalls(kept: readonly PlayerCall[], made: readonly PlayerCall[]): PlayerCall[] {
  const replaced = new Set(made.map((call) => call.player_id));

  return [...kept.filter((call) => !replaced.has(call.player_id)), ...made];
}

const FreeAgentsPanelMessage = UiSchema.TaggedEnum({
  UpdatedSearch: { text: Schema.String },
  ClickedPosition: { position: Schema.String },
  ClickedNeed: { need: Schema.String },
  /** A need or position picked from a phone's list, "" for none: set, not toggled. */
  PickedNeed: { need: Schema.String },
  PickedPosition: { position: Schema.String },
  ClickedClearFilters: {},
  ClickedSortHeader: { sort: Schema.NullOr(SortState) },
  PickedTab: { tab: Schema.String },
  ClickedStats: {},
  ClickedPreviousPage: {},
  ClickedNextPage: {},
  ClickedJudge: {},
  SucceededJudgeFreeAgents: { made: wire<readonly PlayerCall[]>() },
  FailedJudgeFreeAgents: { error: ApiError },
  ClickedPlayer: { id: Schema.String },
  RequestedOpenDrawers: { open: DrawerState },
  RequestedCloseDrawers: {},
});

/**
 * Asks the model for a call on each of `ids`.
 *
 * The judging answers with the calls it made, which go straight into the
 * kept calls of the rows on screen (`shown`, holding `kept`): reading them
 * back is a request for what is already in hand. The kept calls of the other
 * pages read so far are asked again when next shown, since a call outlives
 * its page.
 */
class JudgeFreeAgents extends Command.Service<JudgeFreeAgents>()("league/JudgeFreeAgents", {
  args: {
    competition: Schema.String,
    league: Schema.String,
    ids: Schema.Array(Schema.String),
    shown: Schema.Array(Schema.String),
    kept: wire<readonly PlayerCall[]>(),
  },
  success: FreeAgentsPanelMessage,
  writes: (success, { competition, league, shown, kept }) =>
    success._tag === "SucceededJudgeFreeAgents"
      ? [GetFreeAgentCalls.set({ competition, league, ids: shown }, withCalls(kept, success.made))]
      : [],
  invalidates: () => [GetFreeAgentCalls],
}) {
  static readonly layer = this.toLayer(({ competition, league, ids }) =>
    fetching(() => api.league(competition, league).judgeFreeAgents([...ids])).pipe(
      Effect.match({
        onSuccess: (made) => FreeAgentsPanelMessage.SucceededJudgeFreeAgents({ made }),
        onFailure: (error: ApiError) => FreeAgentsPanelMessage.FailedJudgeFreeAgents({ error }),
      }),
    ),
  );
}

/**
 * Players: who is still out there, for what you need.
 *
 * Opens on the few free agents worth an add for the categories (or, in a
 * points league, the positions) your team is short of — the to-do list's own
 * adds first, so this page and the week's agree — and under them the whole
 * wire, ranked the same way unless a tab or a column asks otherwise. A chip
 * per need narrows the ranking to one of them, for a week chased one
 * category at a time.
 *
 * The pool is four thousand players in football, so the sort, the filters and
 * the paging all happen on the server; the page's query keeps the table on
 * screen while the next page loads. Compare is this page's other mode.
 */
const FreeAgentsPanelNoDeps = Html.component({
  name: "FreeAgentsPanel",
  props: Schema.Struct({ competition: wire<Competition>(), league: wire<League>(), route: AppRoute }),
  model: Schema.Struct({
    drawer: Schema.NullOr(DrawerState),
    search: Schema.String,
    position: Schema.String,
    need: Schema.String,
    sort: Schema.NullOr(SortState),
    offset: Schema.Number,
    tab: Schema.String,
    stats: Schema.Boolean,
    judgeError: Schema.NullOr(ApiError),
  }),
  message: FreeAgentsPanelMessage,
  queries: {
    // Where waivers take blind bids, what has won them, for each row's bid.
    managers: {
      query: GetManagers,
      args: ({ props }) =>
        props.competition.profiles_managers
          ? { competition: props.competition.key, league: props.league.league_id }
          : undefined,
    },
    needs: {
      query: GetTeamNeeds,
      args: ({ props }) =>
        props.competition.reads_needs ? { competition: props.competition.key, league: props.league.league_id } : undefined,
    },
    watchlist: {
      query: GetWatchlist,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id }),
    },
    // The first page ranked by your needs: the picks, and what the page offers. The table's own
    // query is the same one until a tab, a filter or a column asks for another.
    picks: {
      query: GetFreeAgents,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id, ...NEEDS }),
    },
    page: {
      query: GetFreeAgents,
      args: ({ props, model, queries }) => {
        const query = asked({ ...model, club: clubOf(props.route) }, short(queries.needs), watched(queries.watchlist));

        return query && { competition: props.competition.key, league: props.league.league_id, ...query };
      },
    },
    capabilities: { query: GetCapabilities, args: () => ({}) },
    // Kept calls on the rows on screen, read without asking the model: a call
    // outlives the page, and one whose player has moved on since comes back
    // marked stale rather than gone.
    calls: {
      query: GetFreeAgentCalls,
      args: ({ props, queries }) => {
        const ids = shownIds(queries.page);

        return canJudge(queries.capabilities, props.competition) && ids.length > 0
          ? { competition: props.competition.key, league: props.league.league_id, ids }
          : undefined;
      },
    },
  },
}).make({
  init: () => ({
    drawer: null,
    search: "",
    position: "",
    need: "",
    sort: null,
    offset: 0,
    tab: "needs",
    stats: false,
    judgeError: null,
  }),
  // Any change to what is being asked for starts again at the first page.
  update: {
    UpdatedSearch: ($, { text }) => $.evolve({ search: text, offset: 0 }),
    ClickedPosition: ($, { position }) =>
      $.evolve({ position: (current) => (current === position ? "" : position), offset: 0 }).viewTransition([MARKER]),
    ClickedNeed: ($, { need }) =>
      $.evolve({ need: (current) => (current === need ? "" : need), sort: null, offset: 0 }).viewTransition([MARKER]),
    PickedNeed: ($, { need }) => $.evolve({ need, sort: null, offset: 0 }),
    PickedPosition: ($, { position }) => $.evolve({ position, offset: 0 }),
    ClickedClearFilters: ($) => $.evolve({ search: "", position: "", need: "", offset: 0 }),
    ClickedSortHeader: ($, { sort }) => $.evolve({ sort, offset: 0 }),
    PickedTab: ($, { tab }) => $.evolve({ tab, sort: null, need: "", offset: 0 }).viewTransition([MARKER]),
    ClickedStats: ($) => $.evolve({ stats: (shown) => !shown }),
    ClickedPreviousPage: ($) => $.evolve({ offset: (offset) => Math.max(0, offset - pageSize($.queries.page)) }),
    ClickedNextPage: ($) => $.evolve({ offset: (offset) => offset + pageSize($.queries.page) }),
    // The first rows on screen: the sort has already put the ones worth a
    // call first, whichever sort that is. As many as the server judges at
    // once: a screen's worth of the best.
    ClickedJudge: ($) =>
      $.evolve({ judgeError: null }).run(
        JudgeFreeAgents.make({
          competition: $.props.competition.key,
          league: $.props.league.league_id,
          ids: shownIds($.queries.page).slice(0, judgedAtOnce($.queries.capabilities)),
          shown: shownIds($.queries.page),
          kept: AsyncResult.isSuccess($.queries.calls) ? $.queries.calls.value : [],
        }),
      ),
    SucceededJudgeFreeAgents: ($) => $.evolve({ judgeError: null }),
    FailedJudgeFreeAgents: ($, { error }) => $.evolve({ judgeError: error }),
    ClickedPlayer: ($, { id }) => $.evolve({ drawer: playerDrawer(id) }),
    RequestedOpenDrawers: ($, { open }) => $.evolve({ drawer: open }),
    RequestedCloseDrawers: ($) => $.evolve({ drawer: null }),
  },
  view: (h, model) => {
    const { competition, league } = h.props;
    const judging = h.isRunning(JudgeFreeAgents);
    const judges = canJudge(h.queries.capabilities, competition);
    const calls = new Map((AsyncResult.isSuccess(h.queries.calls) ? h.queries.calls.value : []).map((c) => [c.player_id, c]));
    const needs = short(h.queries.needs);
    const offered = AsyncResult.isSuccess(h.queries.picks) ? h.queries.picks.value : null;
    // The needs your build keeps: one it punts is not ranked by, so it is not offered as a chip either.
    const kept = (needs?.weak ?? []).filter((need) => !offered?.punted.includes(need));
    const watchIds = watched(h.queries.watchlist);
    const club = clubOf(h.props.route);
    const filtered = Boolean(model.search || model.position || model.need || club);

    const drawers = Drawers(h, {
      props: { competition: competition.key, league: league.league_id, open: model.drawer },
      onEmit: {
        RequestedOpen: ({ open }) => FreeAgentsPanelMessage.RequestedOpenDrawers({ open }),
        RequestedClose: () => FreeAgentsPanelMessage.RequestedCloseDrawers(),
      },
    });

    const header = [
      LeagueHeader(h, { competition, league }),
      h.div
        .class("flex flex-wrap items-center justify-between gap-2 px-5 pt-4")
        .children(
          PlayersModes(h, { competition, league: league.league_id, current: "players", position: model.position }),
          offered && Budget(h, { budget: offered.budget }),
        ),
      offered && BuildApplied(h, { punted: offered.punted, change: changeAt(competition, league.league_id), class: "px-5 pt-2" }),
    ];

    const picks =
      offered &&
      NeedsPicks(h, {
        picks: picksOf(offered),
        short: kept,
        onOpen: (id) => FreeAgentsPanelMessage.ClickedPlayer({ id }),
      });

    const tabs = Tabs(h, {
      group: "free-agent-views",
      tabs: tabsOf(offered),
      current: model.tab,
      onPick: (tab) => FreeAgentsPanelMessage.PickedTab({ tab }),
      class: "-my-1 normal-case tracking-normal",
    });

    // The Watchlist tab with nobody starred lists nobody, rather than asking for everyone.
    const unstarred = model.tab === "watch" && watchIds !== null && watchIds.length === 0;
    const result = h.queries.page;

    if (unstarred || !AsyncResult.isSuccess(result))
      return h.div.class("contents").children(
        ...header,
        h.div.class("flex flex-col gap-4 p-5").children(
          picks,
          Card(h).children(
            CardHeader(h).children(tabs),
            unstarred
              ? Empty(h, { title: "Nobody starred", detail: "Star a free agent to watch for a role opening." })
              : QueryState(h, result, { lines: 6 }),
          ),
        ),
        drawers,
      );

    const data = result.value;
    const total = data.total;
    const size = data.limit;
    const shown = data.players.length;
    const offset = model.offset;
    const foldable = new Set(data.players.flatMap((p) => p.folded));
    const folded = model.stats ? new Set<string>() : foldable;
    const marked = data.players.some((p) => p.pickup !== null);

    const profiles = Option.getOrUndefined(AsyncResult.value(h.queries.managers));

    const rows = data.players.map((card) =>
      wireRow(card, { folded, marked, bids: (c) => bidFor(profiles, c.columns[POSITION]) }),
    );

    return h.div.class("contents").children(
      ...header,
      h.div.class("flex flex-col gap-4 p-5").children(
        picks,
        Card(h).children(
          CardHeader(h).children(
            tabs,
            h.span.class("flex items-center gap-2").children(
              judging && Busy(h).children("judging…"),
              judges &&
                shown > 0 &&
                IconButton(h, {
                  key: "judge",
                  props: {
                    label: `Judge the first ${Math.min(shown, judgedAtOnce(h.queries.capabilities))} shown`,
                    icon: "sparkles",
                    disabled: judging,
                  },
                  onEmit: { Clicked: () => FreeAgentsPanelMessage.ClickedJudge() },
                }),
              foldable.size > 0 &&
                IconButton(h, {
                  key: "stats",
                  props: {
                    label: model.stats ? "Hide category columns" : "Show category columns",
                    icon: model.stats ? "eye-off" : "eye",
                    pressed: model.stats,
                  },
                  onEmit: { Clicked: () => FreeAgentsPanelMessage.ClickedStats() },
                }),
              h.span.class("whitespace-nowrap tabular-nums").children(total === 0 ? "none" : `${offset + 1}-${offset + shown} of ${total.toLocaleString()}`),
            ),
          ),
          model.judgeError !== null && ErrorNote(h, { error: model.judgeError, class: "mx-4 my-3", key: "judge" }),

          h.div.class("flex flex-wrap items-center gap-2 border-b border-border px-4 py-3").children(
            // Grows from a floor, so on a phone the chips wrap under it rather than squeezing it shut.
            SearchInput(h, "flex-[1_1_14rem]")
              .attrs({ placeholder: "Search by name, club or status", "aria-label": "Search available players" })
              .value(model.search)
              .on("input", ({ value }) => FreeAgentsPanelMessage.UpdatedSearch({ text: value })),
            // Each of your needs, to rank by that one alone: chips, or on a phone one list beside the positions'.
            kept.length > 0 &&
              ChoiceFilter(h, {
                label: "Need",
                group: "free-agent-needs",
                choices: kept,
                current: model.need,
                onToggle: (need) => FreeAgentsPanelMessage.ClickedNeed({ need }),
                onPick: (need) => FreeAgentsPanelMessage.PickedNeed({ need }),
                anyLabel: "Any need",
              }),
            // The club a schedule grid sent you here for: its own link back to every club.
            club &&
              h.a
                .key("club")
                .attrs({
                  href: href(competition.key, league.league_id, "players"),
                  "aria-label": `${club} only: show every club`,
                  class: cn(
                    "flex h-9 items-center gap-1.5 rounded-md bg-primary px-3 font-mono text-[11px] uppercase tracking-[0.06em] text-primary-foreground max-md:h-11",
                    pressable,
                  ),
                })
                .children(club, Icon(h, "x", { class: "size-3" })),
            // Off the unfiltered pool, so choosing one leaves the others; labelled where a need
            // can be a position too ("Need TE" ranks, "Pos TE" filters).
            data.positions.length > 0 &&
              ChoiceFilter(h, {
                label: kept.length > 0 ? "Pos" : "",
                group: "free-agent-positions",
                choices: data.positions,
                current: model.position,
                onToggle: (position) => FreeAgentsPanelMessage.ClickedPosition({ position }),
                onPick: (position) => FreeAgentsPanelMessage.PickedPosition({ position }),
                anyLabel: "Any position",
              }),
            filtered &&
              IconButton(h, {
                key: "clear",
                props: { label: "Clear filters", icon: "x" },
                onEmit: { Clicked: () => FreeAgentsPanelMessage.ClickedClearFilters() },
              }),
          ),

          RosterTable(h, {
            players: rows,
            hints: data.hints,
            empty: {
              title: filtered ? "Nothing matches" : "Nobody available",
              detail: filtered ? "Try another filter, or clear them." : "",
            },
            sort: model.sort,
            onSort: (sort) => FreeAgentsPanelMessage.ClickedSortHeader({ sort }),
            onOpen: (id) => FreeAgentsPanelMessage.ClickedPlayer({ id }),
            inline: (player) =>
              data.watchable
                ? [
                    WatchToggle(h, {
                      key: `watch-${player.player_id}`,
                      props: { competition: competition.key, league: league.league_id, player: player.player_id },
                    }),
                  ]
                : [],
            detail: (player) => {
              const call = calls.get(player.player_id);

              return call === undefined ? null : [CallLine(h, call)];
            },
          }),

          total > size &&
            h.div.class("flex items-center justify-between border-t border-border px-4 py-3").children(
              Meta(h).children(`Page ${Math.floor(offset / size) + 1} of ${Math.ceil(total / size)}`),
              h.div.class("flex items-center gap-1").children(
                IconButton(h, {
                  key: "previous",
                  props: { label: "Previous page", icon: "chevron-left", disabled: offset === 0 },
                  onEmit: { Clicked: () => FreeAgentsPanelMessage.ClickedPreviousPage() },
                }),
                IconButton(h, {
                  key: "next",
                  props: { label: "Next page", icon: "chevron-right", disabled: offset + size >= total },
                  onEmit: { Clicked: () => FreeAgentsPanelMessage.ClickedNextPage() },
                }),
              ),
            ),
        ),
      ),
      drawers,
    );
  },
});

export const FreeAgentsPanel = FreeAgentsPanelNoDeps.pipe(Component.provide(JudgeFreeAgents.layer));

type Page = AsyncResult.AsyncResult<{ readonly players: readonly { readonly player_id: string }[]; readonly limit: number }, ApiError>;

/** The ids of the rows on screen, kept while the next page loads. */
function shownIds(page: Page): string[] {
  return AsyncResult.isSuccess(page) ? page.value.players.map((p) => p.player_id) : [];
}

/** How many rows a page holds, as the server said on the last one. */
function pageSize(page: Page): number {
  return AsyncResult.isSuccess(page) ? page.value.limit : 0;
}

type Needs = AsyncResult.AsyncResult<readonly (Short & { readonly is_mine: boolean })[], ApiError>;

/** Your own team's needs, once read; null where the competition reads none or they have not loaded. */
function short(needs: Needs): Short | null {
  return AsyncResult.isSuccess(needs) ? (needs.value.find((n) => n.is_mine) ?? null) : null;
}

type Watched = AsyncResult.AsyncResult<{ readonly player_ids: readonly string[] }, ApiError>;

/** The starred players' ids, once read; null before. */
function watched(watchlist: Watched): readonly string[] | null {
  return AsyncResult.isSuccess(watchlist) ? watchlist.value.player_ids : null;
}

type Capabilities = AsyncResult.AsyncResult<{ readonly ai: boolean; readonly limits: { readonly judged: number } }, ApiError>;

/** Whether the wire can be judged here: a model configured, and a competition that judges its wire. */
function canJudge(capabilities: Capabilities, competition: Competition): boolean {
  return AsyncResult.isSuccess(capabilities) && capabilities.value.ai && competition.judges_wire;
}

/** As many as the server judges at once: a screen's worth of the best. */
function judgedAtOnce(capabilities: Capabilities): number {
  return AsyncResult.isSuccess(capabilities) ? capabilities.value.limits.judged : 0;
}
