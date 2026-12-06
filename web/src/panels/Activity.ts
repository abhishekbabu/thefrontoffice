import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Row } from "@/components/league/action-row";
import { DrawerState, Drawers, moveDrawer } from "@/components/league/drawers";
import { MoveRow } from "@/components/league/move";
import { VerdictLine } from "@/components/league/verdicts";
import { LeagueHeader } from "@/components/league/page-header";
import { ListCard } from "@/components/ui/list";
import { StatList } from "@/components/ui/stat";
import { Empty, QueryState } from "@/components/ui/state";
import { GetMoves, type LoggedMove } from "@/lib/queries/moves";
import { GetSeason } from "@/lib/queries/teams";
import { AppRoute } from "@/lib/route";
import { moment } from "@/lib/times";
import type { ActivityRow, Competition, League } from "@/lib/types";
import { wire } from "@/lib/wire";

const ActivityPanelMessage = UiSchema.TaggedEnum({
  ClickedMove: { move: wire<ActivityRow>() },
  RequestedOpenDrawers: { open: DrawerState },
  RequestedCloseDrawers: {},
});

/**
 * What the league did lately, newest first; a row opens the move in full.
 *
 * The row says it in one line, which is all a scan needs. The move itself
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
  model: Schema.Struct({ drawer: Schema.NullOr(DrawerState) }),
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
  init: () => ({ drawer: null }),
  update: {
    ClickedMove: ($, { move }) => $.evolve({ drawer: moveDrawer(move) }),
    RequestedOpenDrawers: ($, { open }) => $.evolve({ drawer: open }),
    RequestedCloseDrawers: ($) => $.evolve({ drawer: null }),
  },
  view: (h, model) => {
    const { competition, league } = h.props;
    const rows = Option.getOrUndefined(AsyncResult.value(h.queries.schedule))?.activity;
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
      LeagueHeader(h, { competition, league }),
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
        h.div.class("p-5").children(
          ListCard(h, {
            title: "Recent activity",
            count: `${rows.length} moves`,
            children: rows.map((row, i) =>
              MoveRow(h, { move: row, onOpen: ActivityPanelMessage.ClickedMove({ move: row }) }).key(`${row.when}-${i}`),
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
