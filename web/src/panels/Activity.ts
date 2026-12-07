import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Row } from "@/components/league/action-row";
import { DrawerState, Drawers, moveDrawer } from "@/components/league/drawers";
import { VerdictLine } from "@/components/league/verdicts";
import { LeagueHeader } from "@/components/league/page-header";
import { Badge } from "@/components/ui/badge";
import { MARKER } from "@/components/ui/controls/tabs";
import { ToggleChip } from "@/components/ui/controls/toggle";
import { Meta } from "@/components/ui/label";
import { ListCard, ListRow } from "@/components/ui/list";
import { StatList } from "@/components/ui/stat";
import { Empty, QueryState } from "@/components/ui/state";
import { GetMoves, type LoggedMove } from "@/lib/queries/moves";
import { GetSeason } from "@/lib/queries/teams";
import { AppRoute } from "@/lib/route";
import { moment } from "@/lib/times";
import type { ActivityRow, Competition, League, ScheduleRow } from "@/lib/types";
import { wire } from "@/lib/wire";

/** Which of the league's moves the list holds. */
const Filter = Schema.Literals(["all", "mine", "opponent", "trades"]);

type Filter = typeof Filter.Type;

const ActivityPanelMessage = UiSchema.TaggedEnum({
  ClickedFilter: { filter: Filter },
  ClickedMove: { move: wire<ActivityRow>() },
  RequestedOpenDrawers: { open: DrawerState },
  RequestedCloseDrawers: {},
});

/**
 * What the league did lately, newest first; a row opens the move in full.
 *
 * The row says it in one line, which is all a scan needs: when, who, what kind,
 * who came in and who went out. Filters narrow it to your moves, this week's
 * opponent's, or the trades — each offered only where the league has one. The move itself
 * names each player and whose roster took him. A player there opens his page,
 * and his Back link returns to the move (`Drawers`).
 *
 * Above it, the moves you made of those the app suggested: why each was
 * suggested then, and what its players have scored since, where the
 * competition can say. Absent until you make one.
 */
export const ActivityPanel = Html.component({
  name: "ActivityPanel",
  props: Schema.Struct({ competition: wire<Competition>(), league: wire<League>(), route: AppRoute }),
  model: Schema.Struct({ drawer: Schema.NullOr(DrawerState), filter: Filter }),
  message: ActivityPanelMessage,
  queries: {
    schedule: {
      query: GetSeason,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id }),
    },
    moves: {
      query: GetMoves,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id }),
    },
  },
}).make({
  init: () => ({ drawer: null, filter: "all" as const }),
  update: {
    ClickedFilter: ($, { filter }) => $.evolve({ filter }).viewTransition([MARKER]),
    ClickedMove: ($, { move }) => $.evolve({ drawer: moveDrawer(move) }),
    RequestedOpenDrawers: ($, { open }) => $.evolve({ drawer: open }),
    RequestedCloseDrawers: ($) => $.evolve({ drawer: null }),
  },
  view: (h, model) => {
    const { competition, league } = h.props;
    const loaded = Option.getOrUndefined(AsyncResult.value(h.queries.schedule));
    const rows = loaded?.activity;
    const season = loaded?.season ?? [];
    const shown = rows === undefined ? [] : model.filter === "all" ? rows : rows.filter(FILTERS[model.filter]);
    // Left out while it loads or fails: the league's own moves are the page, these an addition to it.
    const made = Option.getOrUndefined(AsyncResult.value(h.queries.moves)) ?? [];

    const logged = (move: LoggedMove) =>
      Row(h, {
        key: move.key,
        badge: { label: "Made", variant: "muted" },
        title: move.title,
        reason: move.reason,
        when: move.made_at ? moment(move.made_at) : "",
        detail: [
          move.verdict && VerdictLine(h, { verdict: move.verdict, stale: false }),
          move.outcome.length > 0 && StatList(h, { stats: move.outcome }),
        ],
      });

    return h.div.class("contents").children(
      LeagueHeader(h, { competition, league, tab: "activity" }),
      made.length > 0 &&
        h.div.class("p-5 pb-0").children(
          ListCard(h, {
            title: "Your moves",
            count: `${made.length} made`,
            children: [h.ul.class("flex flex-col").children(made.map(logged))],
          }),
        ),
      QueryState(h, h.queries.schedule, { lines: 6 }),
      rows !== undefined && rows.length === 0 && Empty(h, { title: "No activity" }),
      rows !== undefined &&
        rows.length > 0 &&
        h.div.class("flex flex-col gap-3 p-5").children(
          Filters(h, {
            rows,
            opponent: facing(season),
            current: model.filter,
            onPick: (filter) => ActivityPanelMessage.ClickedFilter({ filter }),
          }),
          shown.length === 0
            ? Empty(h, { title: "Nothing lately" })
            : ListCard(h, {
                title: "Recent activity",
                count: `${shown.length} moves`,
                children: shown.map((row, i) =>
                  ActivityLine(h, { move: row, onOpen: ActivityPanelMessage.ClickedMove({ move: row }) }).key(
                    `${row.when}-${row.who}-${i}`,
                  ),
                ),
              }),
        ),
      Drawers(h, {
        props: { competition: competition.key, league: league.league_id, open: model.drawer },
        onEmit: {
          RequestedOpen: ({ open }) => ActivityPanelMessage.RequestedOpenDrawers({ open }),
          RequestedClose: () => ActivityPanelMessage.RequestedCloseDrawers(),
        },
      }),
    );
  },
});

/** Whether a move moved players between two teams: a trade, whatever the platform calls it. */
const isTrade = (move: ActivityRow) => new Set(move.moves.map((m) => m.manager).filter(Boolean)).size > 1;

const FILTERS: Record<Exclude<Filter, "all">, (move: ActivityRow) => boolean> = {
  mine: (move) => move.is_mine,
  opponent: (move) => move.is_opponent,
  trades: isTrade,
};

/** Who you play this week, where you play anybody: whom the Opponent filter names. */
const facing = (season: readonly ScheduleRow[]) => season.find((row) => row.is_current)?.opponent ?? "";

/**
 * The filters, each offered only where it can hold something: Mine where you
 * moved, Opponent where you play somebody this week, Trades where one was made.
 */
function Filters<M>(
  h: Html.H<M>,
  {
    rows,
    opponent,
    current,
    onPick,
  }: { rows: readonly ActivityRow[]; opponent: string; current: Filter; onPick: (filter: Filter) => M },
) {
  const offered: { id: Filter; label: string }[] = [
    { id: "all", label: "All" },
    ...(rows.some((r) => r.is_mine) ? [{ id: "mine" as const, label: "Mine" }] : []),
    ...(opponent ? [{ id: "opponent" as const, label: `Opponent · ${opponent}` }] : []),
    ...(rows.some(isTrade) ? [{ id: "trades" as const, label: "Trades" }] : []),
  ];

  if (offered.length < 2) return null;

  return h.div.class("flex flex-wrap gap-1.5").children(
    offered.map((f) =>
      ToggleChip(h, {
        pressed: f.id === current,
        onClick: onPick(f.id),
        group: "activity-filter",
      })
        .key(f.id)
        .children(h.span.class("max-w-[16rem] truncate").children(f.label)),
    ),
  );
}

/**
 * One move in one line: when · who · what kind · who came in and who went out.
 *
 * In and out carry a sign as well as a tone, so they read without the hue. A
 * trade names what each side got, as its provider wrote it, and so does a
 * move whose players are unknown.
 */
function ActivityLine<M>(h: Html.H<M>, { move, onOpen }: { move: ActivityRow; onOpen: M }) {
  const added = move.moves.filter((m) => m.change === "added").map((m) => m.player);
  const dropped = move.moves.filter((m) => m.change === "dropped").map((m) => m.player);
  const plain = move.moves.length === 0 || isTrade(move);

  return ListRow(h, { current: move.is_mine, onClick: move.moves.length ? onOpen : undefined, class: "items-center py-2" }).children(
    Meta(h, { class: "w-12 shrink-0" }).children(move.when),
    // Columns that hold their width whatever a row carries, so every move starts at the same place:
    // the opponent's tag sits with his name, and the kind of move has one width for all of them.
    h.span.class("flex w-28 min-w-0 shrink-0 items-center gap-1.5 sm:w-44").children(
      h.span.class("min-w-0 truncate").children(move.who),
      move.is_opponent && Badge(h, { variant: "warn", appearance: "label", class: "shrink-0" }).children("opp"),
    ),
    Badge(h, { variant: "muted", appearance: "label", class: "w-20 shrink-0 justify-center max-sm:hidden" }).children(move.what),
    h.span.class("min-w-0 flex-1 truncate font-mono text-[12px]").children(
      plain
        ? h.span.class("text-muted-foreground").children(move.detail)
        : [
            added.length > 0 && h.span.class("text-ok").children(`+${added.join(", +")}`),
            added.length > 0 && dropped.length > 0 && " ",
            dropped.length > 0 && h.span.class("text-muted-foreground").children(`−${dropped.join(", −")}`),
          ],
    ),
    move.bid && h.span.class("shrink-0 font-mono text-[11px] tabular-nums").children(move.bid),
  );
}
