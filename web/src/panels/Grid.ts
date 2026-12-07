import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { LeagueHeader } from "@/components/league/page-header";
import { PlayersModes } from "@/components/league/players/modes";
import { WeekStepper, stepWeek, weekShown } from "@/components/league/week-stepper";
import { Card, CardHeader } from "@/components/ui/card";
import { IconButton } from "@/components/ui/controls/icon-button";
import { ToggleChip } from "@/components/ui/controls/toggle";
import { SortState } from "@/components/ui/data-table";
import { META, Meta } from "@/components/ui/label";
import { Empty, QueryState } from "@/components/ui/state";
import { GetScheduleGrid, GetWeek } from "@/lib/queries/week";
import { AppRoute } from "@/lib/route";
import type { Competition, League } from "@/lib/types";
import { cn } from "@/lib/utils";
import { wire } from "@/lib/wire";
import { gridOf, type ScheduleGrid } from "@/panels/grid/counts";
import { playingOn, sorted, takeaway } from "@/panels/grid/order";
import { GridTable } from "@/panels/grid/table";

const GridPanelMessage = UiSchema.TaggedEnum({
  ClickedSortHeader: { sort: Schema.NullOr(SortState) },
  ClickedPeriod: { key: Schema.String },
  ClickedClearPeriods: {},
  ClickedPosition: { position: Schema.String },
  RequestedWeekStepper: { week: Schema.Number },
});

/**
 * The schedule grid: every club's games over the league's own lineup periods
 * — a week's days where lineups are set daily, the weeks to the fantasy
 * final, the gameweeks ahead — and how hard each opponent is.
 *
 * Opens on its answer in one line (the clubs whose games fit your lineup, or
 * the easiest run through the league's marked periods), then the grid. One
 * component for every sport: a column is whatever period the league sets a
 * lineup for, and every figure and mark comes from the server's grid, offered
 * where the competition draws one (`draws_grid`).
 *
 * Position chips read each opponent's strength against them (several at
 * once: a G slot's PG and SG), and Fits with them where the league counts
 * open slots; a period chip keeps the clubs playing in every period checked;
 * a club opens the free agents on it.
 */
export const GridPanel = Html.component({
  name: "GridPanel",
  props: Schema.Struct({ competition: wire<Competition>(), league: wire<League>(), route: AppRoute }),
  model: Schema.Struct({
    sort: Schema.NullOr(SortState),
    checked: Schema.Array(Schema.String),
    /** The positions picked, none for any; null until one is picked, when the address's `?position=` stands. */
    positions: Schema.NullOr(Schema.Array(Schema.String)),
  }),
  message: GridPanelMessage,
  queries: {
    summary: {
      query: GetWeek,
      args: ({ props }) =>
        props.competition.browses_weeks
          ? { competition: props.competition.key, league: props.league.league_id }
          : undefined,
    },
    grid: {
      query: GetScheduleGrid,
      args: ({ props }) => ({
        competition: props.competition.key,
        league: props.league.league_id,
        week: props.route._tag === "View" ? (props.route.search.week ?? null) : null,
      }),
    },
  },
}).make({
  init: () => ({ sort: null, checked: [], positions: null }),
  update: ($, message) => {
    const range = Option.getOrUndefined(AsyncResult.value($.queries.summary))?.weeks ?? undefined;
    const { shown } = weekShown(range, $.props.route);

    return GridPanelMessage.match(message, {
      ClickedSortHeader: ({ sort }) => $.evolve({ sort }),
      ClickedPeriod: ({ key }) =>
        $.evolve({ checked: (checked) => (checked.includes(key) ? checked.filter((each) => each !== key) : [...checked, key]) }),
      ClickedClearPeriods: () => $.evolve({ checked: [] }),
      // "Any" clears the pick; a position toggles in it, so a G slot's PG and SG can be weighed together.
      ClickedPosition: ({ position }) => {
        const now = pickedOf($.model.positions, $.props.route, Option.getOrUndefined(AsyncResult.value($.queries.grid)));

        if (!position) return $.evolve({ positions: [] });

        return $.evolve({ positions: now.includes(position) ? now.filter((p) => p !== position) : [...now, position] });
      },
      // Another week has other periods: what was checked in this one would keep nobody.
      RequestedWeekStepper: ({ week }) =>
        shown === undefined ? $.model : $.evolve({ checked: [] }).run(stepWeek($.props.route, shown, week)),
    });
  },
  view: (h, model) => {
    const { competition, league, route } = h.props;
    const range = Option.getOrUndefined(AsyncResult.value(h.queries.summary))?.weeks ?? undefined;
    const { shown } = weekShown(range, route);
    const grid = Option.getOrUndefined(AsyncResult.value(h.queries.grid));
    const picked = pickedOf(model.positions, route, grid);
    const board = grid && grid.rows.length > 0 ? gridOf(grid, picked) : null;
    const checked = board ? model.checked.filter((key) => board.days.some((day) => day.key === key)) : [];
    const rows = board ? sorted(playingOn(board.rows, checked, board.days), model.sort, board.days) : [];
    const answer = grid && board ? takeaway(grid, board.rows, picked) : "";

    return h.div.class("contents").children(
      LeagueHeader(h, {
        competition,
        league,
        children: [
          shown &&
            WeekStepper(h, {
              props: { range: shown, word: competition.week_word },
              onEmit: { RequestedWeek: ({ week }) => GridPanelMessage.RequestedWeekStepper({ week }) },
            }),
        ],
      }),
      h.div
        .class("px-5 pt-4")
        .children(
          PlayersModes(h, { competition, league: league.league_id, current: "grid" }),
        ),
      QueryState(h, h.queries.grid, { lines: 8 }),
      grid !== undefined && board === null && Empty(h, { title: `No schedule to grid this ${competition.week_word}` }),
      grid !== undefined &&
        board !== null &&
        h.div.class("flex flex-col gap-4 p-5").children(
          answer && h.p.class("text-[15px] font-semibold").children(answer),
          grid.note && h.p.class(cn(META, "-mt-2")).children(grid.note),
          Card(h).children(
            CardHeader(h).children(
              h.span("Schedule grid"),
              h.span(`${rows.length} of ${board.rows.length} teams · ${board.days.length} ${grid.period}s`),
            ),
            h.div.class("contents").children(
    grid.positions.length > 0 &&
      h.div.class("flex flex-wrap items-center gap-2 border-b border-border px-4 py-3").children(
        Meta(h).children("For"),
        ...["", ...grid.positions].map((each) =>
          ToggleChip(h, {
            pressed: each ? picked.includes(each) : picked.length === 0,
            onClick: GridPanelMessage.ClickedPosition({ position: each }),
            class: "font-mono text-[11px] uppercase tracking-[0.06em]",
          })
            .key(each || "any")
            .children(each || "Any"),
        ),
      ),
    // A two-week period's days wrap to four rows of chips on a phone: there they are one row that scrolls.
    h.div.class("flex items-center gap-2 overflow-x-auto border-b border-border px-4 py-3 sm:flex-wrap [&>*]:shrink-0").children(
      Meta(h).children("Plays in"),
      ...board.days.flatMap((day) =>
        day.teams === 0
          ? []
          : ToggleChip(h, {
              pressed: checked.includes(day.key),
              onClick: GridPanelMessage.ClickedPeriod({ key: day.key }),
              class: "font-mono text-[11px]",
            })
              .key(day.key)
              .attr("aria-label", `Plays ${day.title || day.label}`)
              .children(day.label),
      ),
      checked.length > 0 &&
        IconButton(h, {
          key: "clear",
          props: { label: `Clear ${grid.period}s`, icon: "x" },
          onEmit: { Clicked: () => GridPanelMessage.ClickedClearPeriods() },
        }),
    ),
  ),
            rows.length === 0
              ? Empty(h, { title: `No team plays in every ${grid.period} checked` })
              : GridTable(h, {
                  grid,
                  days: board.days,
                  rows,
                  picked,
                  sort: model.sort,
                  onSort: (sort) => GridPanelMessage.ClickedSortHeader({ sort }),
                  clubHref: (club) =>
                    AppRoute.print(
                      AppRoute.View({
                        params: { competition: competition.key, league: league.league_id, view: "players" },
                        search: { club },
                      }),
                    ),
                }),
            h.p
              .class(cn(META, "px-4 py-3 leading-relaxed"))
              .children(
                [
                  "+ soft, − tough (the scale's quarters)",
                  grid.periods.some((p) => p.mark) && `★ ${grid.periods.find((p) => p.mark)?.mark ?? ""}`,
                  grid.numbered && "the number is the rank, 1 the easiest",
                  (board.fits || grid.periods.some((p) => p.facing)) && "Y/O: your players, and that period's opponent's",
                ]
                  .filter(Boolean)
                  .join(" · "),
              ),
          ),
        ),
    );
  },
});

/**
 * The positions picked: those picked on the page, else the address's `?position=` — one position, or a slot that
 * takes several (G, read through the grid's `groups` as PG and SG) — kept to those the grid reads strength against.
 */
function pickedOf(chosen: readonly string[] | null, route: AppRoute, grid: ScheduleGrid | undefined): string[] {
  const offered = grid?.positions ?? [];
  const groups = new Map((grid?.groups ?? []).map((group) => [group.label, group.positions]));
  const asked = chosen ?? (route._tag === "View" && route.search.position ? [route.search.position] : []);

  return offered.filter((position) => asked.some((each) => each === position || groups.get(each)?.includes(position)));
}
