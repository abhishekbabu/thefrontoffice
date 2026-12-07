import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Drawers, DrawerState, playerDrawer } from "@/components/league/drawers";
import { WatchToggle } from "@/components/league/moves/watch";
import { LeagueHeader } from "@/components/league/page-header";
import { PlayersModes } from "@/components/league/players/modes";
import { answer, FILTERS, filtered, type TrendFilter } from "@/components/league/players/trend-board";
import { Moves, TrendLine } from "@/components/league/players/trend-rows";
import { RoleChip } from "@/components/league/roles/role-chip";
import { Badge } from "@/components/ui/badge";
import { Hint } from "@/components/ui/overlays/hint";
import { Card, CardHeader } from "@/components/ui/card";
import { IconButton } from "@/components/ui/controls/icon-button";
import { MARKER } from "@/components/ui/controls/tabs";
import { ToggleChip } from "@/components/ui/controls/toggle";
import { META } from "@/components/ui/label";
import { Empty, QueryState } from "@/components/ui/state";
import { GetUsageTrends } from "@/lib/queries/trends";
import { AppRoute } from "@/lib/route";
import type { components } from "@/lib/schema";
import type { Competition, League } from "@/lib/types";
import { cn } from "@/lib/utils";
import { wire } from "@/lib/wire";

type UsageTrend = components["schemas"]["UsageTrend"];

const TrendsPanelMessage = UiSchema.TaggedEnum({
  PickedFilter: { filter: Schema.Literals(["wire", "mine", "league"]) },
  ClickedPlayer: { id: Schema.String },
  RequestedOpenDrawers: { open: DrawerState },
  RequestedCloseDrawers: {},
});

/** A row's reason: a chip in its short form, whole; the name beside it gives way first. */
const WHY = "flex shrink-0";

/** What a new starter's tag says in full, and whether his starts were named or read off his playing time. */
const starterNote = (trend: UsageTrend) =>
  `Started each of his recent games after mostly coming off the bench${trend.start_source === "inferred" ? " (inferred from playing time)" : ""}`;

/** What an empty filter says; the wire's says nothing, its answer above having said it. */
const EMPTY: Record<TrendFilter, string> = {
  wire: "",
  mine: "None of yours has played enough to read",
  league: "Nobody has played enough to read",
};

/**
 * Usage trends: whose share of the game is growing before his box score says
 * so — minutes and usage, snaps and targets, minutes and xGI — over his last
 * few games against his season.
 *
 * Opens on the answer, how many rising roles are on your wire, then one line
 * a player: the line of his games, the two shares that moved most, why where a
 * teammate's absence explains it, and Add or Watch for one nobody holds. Wire,
 * Mine and League narrow the board the server picked: every one of yours, and
 * the biggest rising roles held by nobody and by rivals. Offered where the
 * competition reads its players' shares of the game (`reads_trends`).
 */
export const TrendsPanel = Html.component({
  name: "TrendsPanel",
  props: Schema.Struct({ competition: wire<Competition>(), league: wire<League>(), route: AppRoute }),
  model: Schema.Struct({
    filter: Schema.Literals(["wire", "mine", "league"]),
    drawer: Schema.NullOr(DrawerState),
  }),
  message: TrendsPanelMessage,
  queries: {
    trends: {
      query: GetUsageTrends,
      args: ({ props }) =>
        props.competition.reads_trends ? { competition: props.competition.key, league: props.league.league_id } : undefined,
    },
  },
}).make({
  init: () => ({ filter: "wire" as const, drawer: null }),
  update: {
    PickedFilter: ($, { filter }) => $.evolve({ filter }).viewTransition([MARKER]),
    ClickedPlayer: ($, { id }) => $.evolve({ drawer: playerDrawer(id) }),
    RequestedOpenDrawers: ($, { open }) => $.evolve({ drawer: open }),
    RequestedCloseDrawers: ($) => $.evolve({ drawer: null }),
  },
  view: (h, model) => {
    const { competition, league } = h.props;
    const result = h.queries.trends;
    const board = AsyncResult.isSuccess(result) ? result.value : null;
    const rows = board ? filtered(board.trends, model.filter) : [];

    const row = (trend: UsageTrend) =>
      h.li
        .key(trend.player_id)
        .class("flex min-h-11 items-center gap-2 border-b border-border px-4 py-1.5 last:border-b-0 max-md:py-0 md:gap-3")
        .children(
          h.span.class("max-md:hidden").children(TrendLine(h, trend)),
          h.button
            .attrs({
              type: "button",
              // A finger's height on a phone: the row's, not the line's.
              class: "min-w-12 shrink truncate text-left text-[13px] font-medium hover:underline max-md:min-h-11",
            })
            .on("click", TrendsPanelMessage.ClickedPlayer({ id: trend.player_id }))
            .children(trend.name),
          // In a word, shortened on a phone; a screen reader hears it whole.
          trend.breakout &&
            Badge(h, { variant: "ok", appearance: "pill", class: "shrink-0 max-sm:px-1.5" }).children(
              h.span.class("max-sm:sr-only").children("Breakout"),
              h.span.attrs({ class: "sm:hidden", "aria-hidden": "true" }).children("BO"),
            ),
          Moves(h, trend, "ml-auto"),
          // Why, where it is known: a teammate out, else a promotion. Truncated on a phone, in full on hover or focus.
          trend.reason
            ? h.span.class(WHY).children(RoleChip(h, { id: trend.player_id, role: trend.reason, short: true }))
            : trend.new_starter &&
              h.span.class(WHY).children(
                Hint(h, {
                  key: `starter-${trend.player_id}`,
                  props: { label: starterNote(trend), name: `New starter. ${starterNote(trend)}`, class: "shrink-0" },
                  slots: {
                    content: Badge(h, { variant: "info", class: "px-1.5" }).children(
                      h.span.class("max-sm:sr-only").children("New starter"),
                      h.span.attrs({ class: "sm:hidden", "aria-hidden": "true" }).children("New"),
                    ),
                  },
                }),
              ),
          trend.held === "free" &&
            h.span.class("flex shrink-0 items-center").children(
              // A phone taps the name for the same drawer, and has no room for both.
              h.span.class("max-md:hidden").children(
                IconButton(h, {
                key: `add-${trend.player_id}`,
                props: { label: `Add ${trend.name}: open him`, icon: "plus", variant: "ghost" },
                  onEmit: { Clicked: () => TrendsPanelMessage.ClickedPlayer({ id: trend.player_id }) },
                }),
              ),
              board?.watchable &&
                WatchToggle(h, {
                  key: `watch-${trend.player_id}`,
                  props: { competition: competition.key, league: league.league_id, player: trend.player_id },
                }),
            ),
        );

    return h.div.class("contents").children(
      LeagueHeader(h, { competition, league }),
      h.div
        .class("px-5 pt-4")
        .children(
          PlayersModes(h, { competition, league: league.league_id, current: "trends" }),
        ),
      h.div.class("flex flex-col gap-4 p-5").children(
        board === null
          ? QueryState(h, result, { lines: 6 })
          : Card(h).children(
              CardHeader(h).children(h.span("Usage trends"), h.span.class("normal-case tracking-normal").children(`${board.recent} vs ${board.season}`)),
              h.p.class("px-4 pt-3 text-[15px] font-semibold").children(answer(board)),
              h.div.class("flex flex-wrap items-center gap-2 border-b border-border px-4 py-3").children(
                ...FILTERS.map(({ id, label }) =>
                  ToggleChip(h, {
                    pressed: model.filter === id,
                    onClick: TrendsPanelMessage.PickedFilter({ filter: id }),
                    group: "trend-filters",
                  })
                    .key(id)
                    .children(label),
                ),
              ),
              rows.length > 0 ? h.ul.children(...rows.map(row)) : EMPTY[model.filter] && Empty(h, { title: EMPTY[model.filter] }),
              h.p
                .class(cn(META, "px-4 py-3 leading-relaxed"))
                .children("Breakout: two shares up and none down. ↑ ↓ a move past the season by enough to be a role."),
            ),
      ),
      Drawers(h, {
        props: { competition: competition.key, league: league.league_id, open: model.drawer },
        onEmit: {
          RequestedOpen: ({ open }) => TrendsPanelMessage.RequestedOpenDrawers({ open }),
          RequestedClose: () => TrendsPanelMessage.RequestedCloseDrawers(),
        },
      }),
    );
  },
});
