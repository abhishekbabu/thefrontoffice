/**
 * The schedule grid as a table: one row per club, its figures, then a cell per
 * period of the league's (a day, a week, a gameweek) naming its opponents.
 *
 * The periods do not fit beside the rail, so the table scrolls sideways in its
 * own container and the club with its headline figures stays put (pinned),
 * which is also all a phone shows before the periods.
 */
import type { Html } from "@effect/ui/html";
import { nextSort, SortHeader, sortLabel, type SortState } from "@/components/ui/data-table";
import { PINNED, pinStyle, Table, Td, Th } from "@/components/ui/table";
import { ToneMark } from "@/components/ui/tone-mark";
import { cn } from "@/lib/utils";
import { type Day, type Row, type ScheduleGrid, strengthOf } from "@/panels/grid/counts";

type Game = Row["games"][number][number];

/** A word carries the run's state on its own: no sign beside it. */
const WORDS = { good: "", warning: "", neutral: "" };

/** One game: the opponent, "@" away, its rank where the league numbers cells, marked soft or tough, said in full. */
function GameCell<M>(h: Html.H<M>, game: Game, picked: readonly string[], numbered: boolean) {
  const strength = strengthOf(game, picked);
  const rank = numbered && strength.rank !== null ? ` ${strength.rank}` : "";

  return ToneMark(h, {
    value: `${game.home ? "" : "@"}${game.opponent}${rank}`,
    tone: strength.tone,
    label: `${game.home ? "vs" : "at"} ${game.opponent}${strength.detail ? `, ${strength.detail}` : ""}`,
    class: "block whitespace-nowrap font-mono text-[12px]",
  });
}

/** "O2": the period's fantasy opponent holds two players on `club`, said in words to a reader; nothing where none. */
function Against<M>(h: Html.H<M>, day: Day | undefined, club: string) {
  const held = day?.against[club] ?? 0;

  if (!held || !day) return null;

  return h.span
    .attrs({
      "aria-label": `${day.facing} has ${held} here`,
      class: "block font-mono text-[10.5px] text-muted-foreground",
    })
    .children(`O${held}`);
}

/** A club and whose players it carries: "Y2" yours, "O1" your opponent's, in words to a reader. */
function ClubLink<M>(h: Html.H<M>, row: Row, href: string) {
  const held = [row.yours && `${row.yours} yours`, row.theirs && `${row.theirs} your opponent's`].filter(Boolean).join(", ");

  return h.a
    .attrs({
      href,
      "aria-label": `${row.club} free agents${held ? ` (${held})` : ""}`,
      class: "flex items-baseline gap-1.5 font-mono text-[12.5px] font-semibold hover:underline max-md:min-h-11 max-md:items-center",
    })
    .children(
      row.club,
      row.yours > 0 && h.span.class("text-[10.5px] font-normal").children(`Y${row.yours}`),
      row.theirs > 0 && h.span.class("text-[10.5px] font-normal text-muted-foreground").children(`O${row.theirs}`),
    );
}

/**
 * The grid: headings that sort, the summary rows under them (clubs playing in
 * each period, and where the league counts them, your starts, your
 * opponent's and your open slots), then a row per club. A marked period
 * (the fantasy playoffs) carries a ★ in its heading; an off period, or one
 * with no games at all, says so in its Teams cell as well as by its ground.
 */
export function GridTable<M>(
  h: Html.H<M>,
  {
    grid,
    days,
    rows,
    picked,
    sort,
    onSort,
    clubHref,
  }: {
    grid: ScheduleGrid;
    days: readonly Day[];
    rows: readonly Row[];
    picked: readonly string[];
    sort: SortState | null;
    onSort: (next: SortState | null) => M;
    clubHref: (club: string) => string;
  },
) {
  const fits = rows.some((r) => r.fits !== null);
  const [lead, ...rest] = grid.figures;

  // The club and its headline figures, pinned at the widths that hold their headings with a sort arrow.
  const pins = [
    { column: "Team", label: "Team", width: "5.5rem", cell: (r: Row) => ClubLink(h, r, clubHref(r.club)) },
    { column: "Games", label: "G", width: "3rem", cell: (r: Row) => String(r.count) },
    ...(fits ? [{ column: "Fits", label: "Fits", width: "4rem", cell: (r: Row) => String(r.fits ?? 0) }] : []),
    ...(lead ? [{ column: lead.label, label: lead.label, width: "3.5rem", cell: (r: Row) => String(r.figures[lead.label] ?? 0) }] : []),
  ];

  const widths = pins.map((pin) => pin.width);
  const runs = rows.some((r) => r.run !== null);

  const hints = {
    Team: "Club",
    Games: `Games over the ${grid.period}s shown`,
    Fits: `Games in a ${grid.period} your lineup has a slot open${picked.length ? ` a ${picked.join(" or ")} can fill` : ""}`,
    ...Object.fromEntries(grid.figures.map((f) => [f.label, f.hint])),
  };

  // `spoken` names the column to a reader where its key does not: a period by its full title.
  const heading = (column: string, label = column, spoken = column) =>
    SortHeader(h, {
      key: column,
      props: {
        column: label,
        label: sortLabel(spoken, sort?.column === column ? { ...sort, column: spoken } : null, hints),
        side: "right",
        active: sort?.column === column,
        descending: sort?.descending ?? false,
        numeric: column !== "Team",
        dense: true,
      },
      onEmit: { Clicked: () => onSort(nextSort(sort, column)) },
    });

  const ground = (i: number) => (days[i]?.off || days[i]?.teams === 0 ? "bg-muted/60" : "");
  const unpinned = rest.length + (runs ? 1 : 0);

  const teams = (i: number) => {
    const day = days[i];

    if (day === undefined) return "";

    return day.teams === 0 ? "no games" : `${day.teams}${day.off ? " off" : ""}`;
  };

  const summary = (label: string, figure: (i: number) => string) =>
    h.tr.key(label).children(
      Th(h, cn(PINNED, "left-0 px-2 text-right"))
        .attr("colspan", String(pins.length))
        .children(label),
      unpinned > 0 && Th(h, "px-2").attr("colspan", String(unpinned)),
      days.map((day, i) =>
        Th(h, cn("px-2 text-right tabular-nums", ground(i)))
          .key(day.key)
          .children(figure(i)),
      ),
    );

  const counted = days.some((d) => d.yours !== null);

  return Table(h, "w-max")
    .attr("aria-label", "Schedule grid")
    .children(
      h.thead.children(
        h.tr.key("head").children(
          pins.map((pin, i) =>
            Th(h, cn(PINNED, "p-0"))
              .key(pin.column)
              .style(pinStyle(widths, i))
              .children(heading(pin.column, pin.label)),
          ),
          rest.map((f) => Th(h, "w-12 p-0").key(f.label).children(heading(f.label))),
          runs && Th(h, "px-2").key("run").children("Run"),
          days.map((day, i) =>
            Th(h, cn("min-w-14 p-0", ground(i)))
              .key(day.key)
              .children(heading(day.key, day.mark ? `${day.label} ★` : day.label, `${day.title || day.label}${day.mark ? ` (${day.mark})` : ""}`)),
          ),
        ),
        summary("Teams", teams),
        counted && summary("You", (i) => String(days[i]?.yours ?? 0)),
        counted && summary("Opp", (i) => String(days[i]?.theirs ?? 0)),
        days.some((d) => d.facing) && summary("Facing", (i) => days[i]?.facing ?? ""),
        fits && summary("Open", (i) => String(days[i]?.open ?? 0)),
      ),
      h.tbody.children(
        rows.map((row) =>
          h.tr
            .key(row.club)
            .class("transition-colors hover:bg-muted motion-reduce:transition-none")
            .children(
              pins.map((pin, i) =>
                Td(h, cn(PINNED, "px-2", i > 0 && "text-right", pin.column === "Fits" && "font-semibold"))
                  .key(pin.column)
                  .style(pinStyle(widths, i))
                  .children(pin.cell(row)),
              ),
              rest.map((f) =>
                Td(h, "px-2 text-right")
                  .key(f.label)
                  .children(String(row.figures[f.label] ?? 0)),
              ),
              runs &&
                Td(h, "px-2")
                  .key("run")
                  .children(
                    row.run && ToneMark(h, { value: row.run.value, tone: row.run.tone, label: `${row.run.value} run`, marks: WORDS }),
                  ),
              row.games.map((games, i) =>
                Td(h, cn("px-2 text-right", ground(i)))
                  .key(days[i]?.key ?? String(i))
                  .children(
                    games.length
                      ? games.map((game, n) => h.span.key(String(n)).children(GameCell(h, game, picked, grid.numbered)))
                      : grid.idle && (days[i]?.teams ?? 0) > 0 && h.span.class("font-mono text-[11px] uppercase text-muted-foreground").children(grid.idle),
                    Against(h, days[i], row.club),
                  ),
              ),
            ),
        ),
      ),
    );
}
