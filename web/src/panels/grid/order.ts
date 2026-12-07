/**
 * Which of the grid's rows show, in what order, and the one line that answers
 * the grid's question: the clubs playing in every period checked, by the
 * heading clicked, else by how many games fit your lineup (where the league
 * counts open slots) and then by games.
 */
import { type Day, type Row, type ScheduleGrid, strengthOf } from "@/panels/grid/counts";

/** What a sortable column reads: games, Fits, one of the league's figures by label, or 1 where a club plays a period (by key). */
function value(row: Row, column: string, days: readonly Day[]): number {
  if (column === "Games") return row.count;

  if (column === "Fits") return row.fits ?? 0;

  if (column in row.figures) return row.figures[column] ?? 0;

  const at = days.findIndex((day) => day.key === column);

  return at >= 0 && (row.games[at]?.length ?? 0) > 0 ? 1 : 0;
}

/** The default order: the most games that fit your lineup, then the most games, then by name. */
const byDefault = (a: Row, b: Row) => (b.fits ?? 0) - (a.fits ?? 0) || b.count - a.count || a.club.localeCompare(b.club);

/**
 * `rows` ordered by `sort`'s column, ties in the default order; by the
 * default alone without one. Descending puts the most first — or, for a
 * period, the clubs playing in it — and for the club, Z first.
 */
export function sorted(rows: readonly Row[], sort: { column: string; descending: boolean } | null, days: readonly Day[]): Row[] {
  if (sort === null) return [...rows].sort(byDefault);

  const sign = sort.descending ? -1 : 1;

  const order = (a: Row, b: Row) =>
    sort.column === "Team" ? a.club.localeCompare(b.club) : value(a, sort.column, days) - value(b, sort.column, days);

  return [...rows].sort((a, b) => sign * order(a, b) || byDefault(a, b));
}

/** The rows of clubs playing in every one of `checked`, the periods' keys; every row with none checked. */
export function playingOn(rows: readonly Row[], checked: readonly string[], days: readonly Day[]): Row[] {
  const at = checked.flatMap((key) => {
    const found = days.findIndex((day) => day.key === key);

    return found >= 0 ? [found] : [];
  });

  return rows.filter((row) => at.every((i) => (row.games[i]?.length ?? 0) > 0));
}

/**
 * The grid's answer in one line: where the league counts open slots, the
 * clubs with the most games that fit your lineup; elsewhere the easiest run
 * against the positions picked through the league's marked periods (all of
 * them where none is marked); where nothing ranks, the clubs with the most
 * games over those periods.
 */
export function takeaway(grid: ScheduleGrid, rows: readonly Row[], picked: readonly string[]): string {
  if (grid.periods.some((p) => p.open !== null)) {
    const best = Math.max(0, ...rows.map((r) => r.fits ?? 0));
    const leaders = rows.flatMap((r) => (r.fits === best ? [r.club] : []));

    return best === 0 ? "No club's games fit an open slot" : `Most games that fit your lineup: ${leaders.slice(0, 3).join(", ")} (${best})`;
  }

  const marked = grid.periods.some((p) => p.mark);
  const shown = grid.periods.flatMap((p, i) => (!marked || p.mark ? [i] : []));

  const ranked = rows.flatMap((r) => {
    const ranks = shown.flatMap((i) => (r.games[i] ?? []).flatMap((g) => strengthOf(g, picked).rank ?? []));

    return ranks.length ? [{ club: r.club, mean: ranks.reduce((a, b) => a + b, 0) / ranks.length }] : [];
  });

  const first = grid.periods[shown[0] ?? 0]?.label ?? "";
  const last = grid.periods[shown[shown.length - 1] ?? 0]?.label ?? "";
  const span = first === last ? first : `${first}–${last}`;

  if (!ranked.length) {
    const games = rows.map((r) => ({ club: r.club, n: shown.reduce((sum, i) => sum + (r.games[i]?.length ?? 0), 0) }));
    const most = Math.max(0, ...games.map((g) => g.n));
    const leaders = games.flatMap((g) => (g.n === most ? [g.club] : []));

    return most === 0 ? "" : `Most games ${span}: ${leaders.slice(0, 3).join(", ")} (${most})`;
  }

  const easiest = ranked.sort((a, b) => a.mean - b.mean || a.club.localeCompare(b.club)).slice(0, 2).map((r) => r.club);

  return `Easiest ${picked.length ? `${picked.join("/")} ` : ""}run ${span}: ${easiest.join(", ")}`;
}
