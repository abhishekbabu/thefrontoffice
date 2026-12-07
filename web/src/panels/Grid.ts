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
import { GetGamesOf, GetWeek } from "@/lib/queries/week";
import { AppRoute } from "@/lib/route";
import type { Competition, League, Slate } from "@/lib/types";
import { cn } from "@/lib/utils";
import { wire } from "@/lib/wire";
import { gridOf, median } from "@/panels/grid/counts";
import { playingOn, sorted } from "@/panels/grid/order";
import { GridTable } from "@/panels/grid/table";

const GridPanelMessage = UiSchema.TaggedEnum({
  ClickedSortHeader: { sort: Schema.NullOr(SortState) },
  ClickedDay: { label: Schema.String },
  ClickedClearDays: {},
  ClickedPosition: { position: Schema.String },
  RequestedWeekStepper: { week: Schema.Number },
});

/**
 * The schedule grid: every club's games across the league's own fantasy week,
 * day by day, with what a streamer is chasing — how many of its games land on
 * a night your lineup has a slot open (Fits), on an off-night, or on the
 * second of a back-to-back.
 *
 * Read off the same slate as Fixtures, so the week, its days and the starts
 * each lineup can make agree with it and with the header's race. Offered
 * where lineups are set a day at a time (`browses_days`); a week the slate
 * counts no days for says so rather than showing an empty grid.
 *
 * A day chip keeps the clubs playing on every day checked; a club opens the
 * free agents on it. Ordered by Fits, then games, until a heading asks for
 * another order.
 */
export const GridPanel = Html.component({
  name: "GridPanel",
  props: Schema.Struct({ competition: wire<Competition>(), league: wire<League>(), route: AppRoute }),
  model: Schema.Struct({
    sort: Schema.NullOr(SortState),
    checked: Schema.Array(Schema.String),
    /** The positions Fits is counted for, none for any; null until one is picked, when the address's `?position=` stands. */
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
    games: {
      query: GetGamesOf,
      args: ({ props, queries }) => {
        const range = Option.getOrUndefined(AsyncResult.value(queries.summary))?.weeks ?? undefined;
        const { shown } = weekShown(range, props.route);

        return shown === undefined
          ? undefined
          : { competition: props.competition.key, league: props.league.league_id, week: shown.week };
      },
    },
  },
}).make({
  init: () => ({ sort: null, checked: [], positions: null }),
  update: ($, message) => {
    const range = Option.getOrUndefined(AsyncResult.value($.queries.summary))?.weeks ?? undefined;
    const { shown } = weekShown(range, $.props.route);

    return GridPanelMessage.match(message, {
      ClickedSortHeader: ({ sort }) => $.evolve({ sort }),
      ClickedDay: ({ label }) =>
        $.evolve({
          checked: (checked) => (checked.includes(label) ? checked.filter((day) => day !== label) : [...checked, label]),
        }),
      ClickedClearDays: () => $.evolve({ checked: [] }),
      // "Any" clears the pick; a position toggles in it, so a G slot's PG and SG can be weighed together.
      ClickedPosition: ({ position }) => {
        const now = pickedOf($.model.positions, $.props.route, Option.getOrUndefined(AsyncResult.value($.queries.games)));

        if (!position) return $.evolve({ positions: [] });

        return $.evolve({ positions: now.includes(position) ? now.filter((p) => p !== position) : [...now, position] });
      },
      // Another week has other days: what was checked in this one would keep nobody.
      RequestedWeekStepper: ({ week }) =>
        shown === undefined ? $.model : $.evolve({ checked: [] }).run(stepWeek($.props.route, shown, week)),
    });
  },
  view: (h, model) => {
    const { competition, league, route } = h.props;
    const range = Option.getOrUndefined(AsyncResult.value(h.queries.summary))?.weeks ?? undefined;
    const { shown } = weekShown(range, route);
    const slate = Option.getOrUndefined(AsyncResult.value(h.queries.games));
    const picked = pickedOf(model.positions, route, slate);
    const grid = slate && slate.days.length > 0 ? gridOf(slate, picked) : null;
    const positions = slate?.positions ?? [];
    const checked = grid ? model.checked.filter((label) => grid.days.some((day) => day.label === label)) : [];
    const rows = grid ? sorted(playingOn(grid.rows, checked, grid.days), model.sort, grid.days) : [];
    const usual = grid ? median(grid.days.map((day) => day.teams).filter((n) => n > 0)) : 0;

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
          PlayersModes(h, { competition: competition.key, league: league.league_id, current: "grid", grid: competition.browses_days }),
        ),
      shown ? QueryState(h, h.queries.games, { lines: 8 }) : QueryState(h, h.queries.summary, { lines: 8 }),
      slate !== undefined && grid === null && Empty(h, { title: `No daily lineups this ${competition.week_word}` }),
      grid !== null &&
        h.div.class("flex flex-col gap-4 p-5").children(
          Card(h).children(
            CardHeader(h).children(
              h.span("Schedule grid"),
              h.span(`${rows.length} of ${grid.rows.length} teams · ${grid.days.length} days`),
            ),
            positions.length > 0 &&
              h.div.class("flex flex-wrap items-center gap-2 border-b border-border px-4 py-3").children(
                Meta(h).children("Fits for"),
                ...["", ...positions].map((each) =>
                  ToggleChip(h, {
                    pressed: each ? picked.includes(each) : picked.length === 0,
                    onClick: GridPanelMessage.ClickedPosition({ position: each }),
                    class: "font-mono text-[11px] uppercase tracking-[0.06em]",
                  })
                    .key(each || "any")
                    .children(each || "Any"),
                ),
              ),
            h.div.class("flex flex-wrap items-center gap-2 border-b border-border px-4 py-3").children(
              Meta(h).children("Plays on"),
              ...grid.days.flatMap((day) =>
                day.games === 0
                  ? []
                  : ToggleChip(h, {
                  pressed: checked.includes(day.label),
                  onClick: GridPanelMessage.ClickedDay({ label: day.label }),
                  class: "font-mono text-[11px]",
                })
                  .key(day.label)
                  .attr("aria-label", `Plays ${day.label}`)
                  .children(day.label.split(" ").slice(0, 2).join(" ")),
              ),
              checked.length > 0 &&
                IconButton(h, {
                  key: "clear",
                  props: { label: "Clear days", icon: "x" },
                  onEmit: { Clicked: () => GridPanelMessage.ClickedClearDays() },
                }),
            ),
            rows.length === 0
              ? Empty(h, { title: "No team plays every day checked" })
              : GridTable(h, {
                  grid,
                  rows,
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
            h.p.class(cn(META, "px-4 py-3 leading-relaxed")).children(
              `Fits: games on a night your lineup has a slot open${picked.length ? ` that a ${picked.join(" or ")} can fill` : ""}. Off: games on a night under ${usual} teams play (the week's median). ` +
                "B2B: second night of a back-to-back. Y/O: your and your opponent's players. " +
                `+ soft defense, − tough (the league's quarters, against ${picked.length ? picked.join(" and ") : "every position"}).`,
            ),
          ),
        ),
    );
  },
});

/**
 * The positions Fits is counted for: those picked on the page, else the address's `?position=` — one position, or
 * a slot that takes several (G, read through `Slate.groups` as PG and SG) — kept to those the slate offers.
 */
function pickedOf(chosen: readonly string[] | null, route: AppRoute, slate: Slate | undefined): string[] {
  const offered = slate?.positions ?? [];
  const groups = new Map((slate?.groups ?? []).map((group) => [group.label, group.positions]));
  const asked = chosen ?? (route._tag === "View" && route.search.position ? [route.search.position] : []);

  return offered.filter((position) => asked.some((each) => each === position || groups.get(each)?.includes(position)));
}
