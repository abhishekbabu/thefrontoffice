/**
 * The schedule grid as a table: one row per club, its figures, then a cell per
 * day of the week naming its opponent.
 *
 * Fourteen days do not fit beside the rail, so the table scrolls sideways in
 * its own container and the club with its three headline figures stays put
 * (`sticky`), which is also all a phone shows before the days.
 */
import type { Html } from "@effect/ui/html";
import { nextSort, SortHeader, type SortState } from "@/components/ui/data-table";
import { Table, Td, Th } from "@/components/ui/table";
import { toneText } from "@/lib/tone";
import { cn } from "@/lib/utils";
import type { Cell, Grid, GridRow } from "@/panels/grid/counts";

/**
 * The columns pinned at the left, each at the sum of the widths before it: the
 * club, then its three headline figures, Games headed "G" to leave a phone room
 * for a day beside them. Each width holds its heading with its sort arrow.
 */
const PINNED = [
  { column: "Team", label: "Team", at: "left-0 w-[5.5rem] min-w-[5.5rem]" },
  { column: "Games", label: "G", at: "left-[5.5rem] w-12 min-w-12" },
  { column: "Fits", label: "Fits", at: "left-[8.5rem] w-16 min-w-16" },
  { column: "Off", label: "Off", at: "left-[12.5rem] w-14 min-w-14" },
] as const;

/** What a heading measures, said on hover and to a screen reader beside its sort. */
const HINTS = new Map([
  ["Team", "Club"],
  ["Games", "Games this week"],
  ["Fits", "Games on a night your lineup has a slot open"],
  ["Off", "Games on an off-night: fewer teams play than on the week's usual day"],
  ["B2B", "Games the night after another"],
]);

const STICKY = "sticky z-10 bg-card";

/** "Mon 30 Nov" as a day column heads it: "Mon 30". */
const short = (label: string) => label.split(" ").slice(0, 2).join(" ");

/** The mark a defense's tone carries beside the club, so softness never rests on colour alone. */
const MARK: Record<Cell["tone"], string> = { good: "+", warning: "−", neutral: "" };

/** What a heading's sort does next, by the column's whole name rather than its short heading. */
function sortLabel(column: string, sort: SortState | null) {
  const said = HINTS.get(column);
  const hint = said ? `${said}. ` : "";

  if (sort?.column !== column) return `${hint}Sort by ${column}, most first`;

  return hint + (sort.descending ? `Sort by ${column}, fewest first` : `Clear sorting by ${column}`);
}

/** One day's game: the opponent, "@" away, its defense marked "+" soft or "−" tough and said in full to a reader. */
function GameCell<M>(h: Html.H<M>, cell: Cell) {
  return h.span
    .attrs({
      "aria-label": `${cell.away ? "at" : "vs"} ${cell.opponent}${cell.defense ? `, ${cell.defense}` : ""}`,
      class: cn("font-mono text-[12px]", toneText(cell.tone)),
    })
    .children(`${cell.away ? "@" : ""}${cell.opponent}`, MARK[cell.tone] && h.sup.class("ml-px").children(MARK[cell.tone]));
}

/** A club and whose players it carries: "Y2" yours, "O1" your opponent's, in words to a reader. */
function ClubLink<M>(h: Html.H<M>, row: GridRow, href: string) {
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
 * The grid: headings that sort, the week's summary rows under them (teams
 * playing each day, then your starts, your opponent's and your open slots),
 * then a row per club. An off-night, or a day with no games at all, says so in its Teams cell as well as by
 * its column's ground.
 */
export function GridTable<M>(
  h: Html.H<M>,
  {
    grid,
    rows,
    sort,
    onSort,
    clubHref,
  }: {
    grid: Grid;
    rows: readonly GridRow[];
    sort: SortState | null;
    onSort: (next: SortState | null) => M;
    clubHref: (club: string) => string;
  },
) {
  const heading = (column: string, label = column) =>
    SortHeader(h, {
      key: column,
      props: {
        column: label,
        label: sortLabel(column, sort),
        side: "right",
        active: sort?.column === column,
        descending: sort?.descending ?? false,
        numeric: column !== "Team",
        dense: true,
      },
      onEmit: { Clicked: () => onSort(nextSort(sort, column)) },
    });

  const offGround = (i: number) => (grid.days[i]?.off || grid.days[i]?.games === 0 ? "bg-muted/60" : "");

  const teams = (i: number) => {
    const day = grid.days[i];

    if (day === undefined) return "";

    return day.games === 0 ? "no games" : `${day.teams}${day.off ? " off" : ""}`;
  };

  const summary = (label: string, figure: (i: number) => string) =>
    h.tr.key(label).children(
      Th(h, cn(STICKY, "left-0 px-2 text-right"))
        .attr("colspan", "4")
        .children(label),
      Th(h, "px-2"),
      grid.days.map((day, i) =>
        Th(h, cn("px-2 text-right tabular-nums", offGround(i)))
          .key(day.label)
          .children(figure(i)),
      ),
    );

  return Table(h, "w-max")
    .attr("aria-label", "Schedule grid")
    .children(
      h.thead.children(
        h.tr.key("head").children(
          PINNED.map((pin) =>
            Th(h, cn(STICKY, pin.at, "p-0"))
              .key(pin.column)
              .children(heading(pin.column, pin.label)),
          ),
          Th(h, "w-12 p-0").key("B2B").children(heading("B2B")),
          grid.days.map((day, i) =>
            Th(h, cn("min-w-14 p-0", offGround(i)))
              .key(day.label)
              .children(heading(day.label, short(day.label))),
          ),
        ),
        summary("Teams", teams),
        summary("You", (i) => String(grid.days[i]?.yours ?? 0)),
        summary("Opp", (i) => String(grid.days[i]?.theirs ?? 0)),
        summary("Open", (i) => String(grid.days[i]?.open ?? 0)),
      ),
      h.tbody.children(
        rows.map((row) =>
          h.tr
            .key(row.club)
            .class("transition-colors hover:bg-muted motion-reduce:transition-none")
            .children(
              Td(h, cn(STICKY, PINNED[0].at, "px-2")).children(ClubLink(h, row, clubHref(row.club))),
              Td(h, cn(STICKY, PINNED[1].at, "px-2 text-right")).children(String(row.games)),
              Td(h, cn(STICKY, PINNED[2].at, "px-2 text-right font-semibold")).children(String(row.fits)),
              Td(h, cn(STICKY, PINNED[3].at, "px-2 text-right")).children(String(row.offNights)),
              Td(h, "px-2 text-right").children(String(row.backToBacks)),
              row.cells.map((cell, i) =>
                Td(h, cn("px-2 text-right", offGround(i)))
                  .key(grid.days[i]?.label ?? String(i))
                  .children(cell && GameCell(h, cell)),
              ),
            ),
        ),
      ),
    );
}
