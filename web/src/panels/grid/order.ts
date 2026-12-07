/**
 * Which of the grid's rows show, and in what order: the clubs playing every
 * day checked, by the heading clicked, else by how many games fit your lineup.
 */
import type { GridDay, GridRow } from "@/panels/grid/counts";

/** The figure columns, as the table heads them. */
const FIGURE = {
  Games: (row: GridRow) => row.games,
  Fits: (row: GridRow) => row.fits,
  Off: (row: GridRow) => row.offNights,
  B2B: (row: GridRow) => row.backToBacks,
} satisfies Record<string, (row: GridRow) => number>;

type Figure = keyof typeof FIGURE;

const isFigure = (column: string): column is Figure => Object.hasOwn(FIGURE, column);

/** What a figure or day column reads: the figure, or for a day (by its label) 1 where the club plays it. */
function value(row: GridRow, column: string, days: readonly GridDay[]): number {
  if (isFigure(column)) return FIGURE[column](row);

  const at = days.findIndex((day) => day.label === column);

  return at >= 0 && row.cells[at] ? 1 : 0;
}

/** The default order: the most games that fit your lineup, then the most games, then by name. */
const byDefault = (a: GridRow, b: GridRow) => b.fits - a.fits || b.games - a.games || a.club.localeCompare(b.club);

/**
 * `rows` ordered by `sort`'s column, ties in the default order; by the
 * default alone without one. Descending puts the most first — or, for a
 * day, the clubs playing it — and for the club, Z first.
 */
export function sorted(
  rows: readonly GridRow[],
  sort: { column: string; descending: boolean } | null,
  days: readonly GridDay[],
): GridRow[] {
  if (sort === null) return [...rows].sort(byDefault);

  const sign = sort.descending ? -1 : 1;

  const order = (a: GridRow, b: GridRow) =>
    sort.column === "Team" ? a.club.localeCompare(b.club) : value(a, sort.column, days) - value(b, sort.column, days);

  return [...rows].sort((a, b) => sign * order(a, b) || byDefault(a, b));
}

/** The rows of clubs playing on every one of `checked`, the days' labels; every row with none checked. */
export function playingOn(rows: readonly GridRow[], checked: readonly string[], days: readonly GridDay[]): GridRow[] {
  const at = checked.flatMap((label) => {
    const found = days.findIndex((day) => day.label === label);

    return found >= 0 ? [found] : [];
  });

  return rows.filter((row) => at.every((i) => row.cells[i]));
}
