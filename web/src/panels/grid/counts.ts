/**
 * The schedule grid's figures as the page reads them, from the server's grid
 * (`ScheduleGrid`): every club's games over the league's lineup periods, each
 * opponent shaded by its strength against the positions picked, and how many
 * games fit your lineup where the league counts open slots.
 *
 * Nothing here knows the sport: a period is a day, a week or a gameweek, a
 * figure is whatever the league sends, and a row's Fits exists only where the
 * periods count open slots.
 */
import type { Answer, LeagueApi } from "@/lib/queries/cache";

export type ScheduleGrid = Answer<LeagueApi["scheduleGrid"]>;

type Period = ScheduleGrid["periods"][number];

type Game = ScheduleGrid["rows"][number]["games"][number][number];

/** One period as the grid's columns read it: the server's, with how many clubs play in it. */
export interface Day extends Period {
  teams: number;
}

/** One club's row: the server's, with its games counted and, where the league counts open slots, its Fits. */
export interface Row {
  club: string;
  games: readonly (readonly Game[])[];
  count: number;
  fits: number | null;
  figures: Readonly<Record<string, number>>;
  run: ScheduleGrid["rows"][number]["run"];
  yours: number;
  theirs: number;
}

/** The grid as the page lays it out: its periods, its rows, and whether they count Fits. */
interface Laid {
  days: Day[];
  rows: Row[];
  fits: boolean;
}

/** Good in the easiest quarter of `scale`, a warning in the hardest, neutral between or without a rank. */
function quartile(rank: number | null, scale: number): Strength["tone"] {
  const quarter = Math.floor(scale / 4);

  if (rank === null || quarter === 0) return "neutral";

  if (rank <= quarter) return "good";

  return rank > scale - quarter ? "warning" : "neutral";
}

/** How hard one game is, against the positions picked, every one at once with none. */
interface Strength {
  rank: number | null;
  tone: "good" | "warning" | "neutral";
  detail: string;
}

/**
 * How hard `game` is against `picked`: their mean rank, toned by where it
 * falls on the scale (the softest quarter good, the toughest a warning, as
 * one rank is), and each position's rank said in full. One position keeps the
 * server's own tone. With nothing picked, or no rank at any picked position,
 * its rank against every position at once.
 */
export function strengthOf(game: Game, picked: readonly string[]): Strength {
  const read = picked.length ? game.strength.filter((s) => picked.includes(s.position)) : [];
  const shown = read.length ? read : game.strength.filter((s) => !s.position);
  const mean = shown.length ? shown.reduce((sum, s) => sum + s.rank, 0) / shown.length : null;
  const rank = mean === null ? null : Math.round(mean);
  const tone = shown.length === 1 ? (shown[0]?.tone ?? "neutral") : quartile(mean, Math.max(0, ...shown.map((s) => s.scale)));

  return { rank, tone, detail: shown.map((s) => s.detail).join("; ") };
}

/**
 * The grid's columns and rows: each period with the clubs playing in it, each
 * row with its games counted and — where the periods count open slots — its
 * Fits: games in a period a slot one of the `picked` positions can fill is
 * open, or any slot with none picked.
 */
export function gridOf(grid: ScheduleGrid, picked: readonly string[]): Laid {
  const fits = grid.periods.some((p) => p.open !== null);
  const days = grid.periods.map((p, i) => ({ ...p, teams: grid.rows.filter((r) => (r.games[i]?.length ?? 0) > 0).length }));

  const fitting = (p: Period) => (picked.length ? p.fits.some((each) => picked.includes(each)) : (p.open ?? 0) > 0);

  const rows = grid.rows.map(
    (r): Row => ({
      club: r.club,
      games: r.games,
      count: r.games.reduce((sum, games) => sum + games.length, 0),
      fits: fits ? r.games.reduce((sum, games, i) => sum + (games.length && grid.periods[i] && fitting(grid.periods[i]) ? games.length : 0), 0) : null,
      figures: r.figures,
      run: r.run,
      yours: r.yours,
      theirs: r.theirs,
    }),
  );

  return { days, rows, fits };
}
