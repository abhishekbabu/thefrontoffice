/**
 * The schedule grid's figures, from the week's slate: each club's games, the
 * off-nights and back-to-backs among them, and how many land on a night your
 * lineup has a slot to fill.
 *
 * The slate already carries every game, each day's starts for both lineups
 * (the server's `lineup.nightly`, the same count the header races) and every
 * club's rostered players and defense, so this only arranges them.
 */
import type { Slate } from "@/lib/types";

type LineupDay = Slate["days"][number];

type ClubWeek = Slate["clubs"][number];

/** One club's game on one day: who it plays, at home or away, and how soft that defense is to play against. */
export interface Cell {
  opponent: string;
  away: boolean;
  /** The opponent's defense in words ('4th-softest of 30'); empty where unread. */
  defense: string;
  tone: ClubWeek["tone"];
}

/** One day of the week as the grid's summary rows read it. */
export interface GridDay extends LineupDay {
  /** Clubs with a game that day. */
  teams: number;
  /** Fewer clubs play than on the week's usual day (`offNight`); never a day with no games. */
  off: boolean;
}

/** One club's row. */
export interface GridRow {
  club: string;
  /** Its game on each of the week's days, in their order; null on a day it does not play. */
  cells: readonly (Cell | null)[];
  games: number;
  /** Its games on a day your lineup has a slot open. */
  fits: number;
  /** Its games on an off-night. */
  offNights: number;
  /** Its games the day after another of its own. */
  backToBacks: number;
  /** Your rostered players on it, and your opponent's. */
  yours: number;
  theirs: number;
}

export interface Grid {
  days: GridDay[];
  rows: GridRow[];
}

const DAY_MS = 86_400_000;

/** The middle of `counts`, the mean of the two middles for an even number; 0 for none. */
export function median(counts: readonly number[]): number {
  const sorted = [...counts].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);

  if (sorted.length === 0) return 0;

  return sorted.length % 2 ? (sorted[mid] ?? 0) : ((sorted[mid - 1] ?? 0) + (sorted[mid] ?? 0)) / 2;
}

/**
 * An off-night: fewer clubs play than on the week's median day. Strictly
 * fewer, so a week of even days has none, and a typical NBA week's eight- and
 * ten-team nights count while its sixteen-team ones do not.
 */
const offNight = (teams: number, usual: number) => teams > 0 && teams < usual;

/**
 * How soft `club` is to play against: for the `positions` picked, its defense
 * against each — the shared tone where they agree, neutral where they
 * differ, each said in full — and with none picked, against every position
 * at once.
 */
function defenseOf(club: ClubWeek | undefined, positions: readonly string[]): Pick<Cell, "defense" | "tone"> {
  if (club === undefined) return { defense: "", tone: "neutral" };

  if (positions.length === 0) return { defense: club.defense, tone: club.tone };

  const picked = club.by_position.filter((each) => positions.includes(each.position));
  const tones = new Set(picked.map((each) => each.tone));
  const [tone = "neutral"] = tones.size === 1 ? tones : [];

  return { defense: picked.map((each) => each.defense).join("; "), tone };
}

/** Whether ISO day `later` is the day after `earlier`. */
const nextDay = (earlier: string, later: string) => Date.parse(`${later}T00:00:00Z`) - Date.parse(`${earlier}T00:00:00Z`) === DAY_MS;

/**
 * The grid for `slate`: one row per club with a game in the week, alphabetical, and every day of the week, one
 * with no games included. With `positions` picked, a club's games fit only on a day a slot one of them can fill is
 * open (`LineupDay.fits`, the server's reading of the league's slots), and its opponents are shaded by their
 * defense against them; with none, any open slot fits and the shading is against every position.
 */
export function gridOf(slate: Pick<Slate, "games" | "days" | "clubs">, positions: readonly string[] = []): Grid {
  const index = new Map(slate.days.map((day, i) => [day.label, i]));
  const clubs = new Map<string, ClubWeek>(slate.clubs.map((club) => [club.club, club]));
  const cells = new Map<string, (Cell | null)[]>();

  const row = (club: string) => {
    const found = cells.get(club) ?? slate.days.map(() => null);

    cells.set(club, found);

    return found;
  };

  const cellOf = (opponent: string, away: boolean): Cell => ({
    opponent,
    away,
    ...defenseOf(clubs.get(opponent), positions),
  });

  for (const game of slate.games) {
    const at = index.get(game.label);

    if (at === undefined) continue;

    row(game.home)[at] = cellOf(game.away, false);

    row(game.away)[at] = cellOf(game.home, true);
  }

  for (const club of clubs.keys()) row(club);

  const teams = slate.days.map((_, i) => [...cells.values()].filter((found) => found[i]).length);
  const usual = median(teams.filter((n) => n > 0));
  const days = slate.days.map((day, i) => ({ ...day, teams: teams[i] ?? 0, off: offNight(teams[i] ?? 0, usual) }));

  const rows = [...cells]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([club, found]): GridRow => {
      const played = days.filter((_, i) => found[i]);

      return {
        club,
        cells: found,
        games: played.length,
        fits: played.filter((day) =>
          positions.length > 0 ? day.fits.some((each) => positions.includes(each)) : day.open > 0,
        ).length,
        offNights: played.filter((day) => day.off).length,
        backToBacks: played.filter((day, i) => i > 0 && nextDay(played[i - 1]?.day ?? "", day.day)).length,
        yours: clubs.get(club)?.yours ?? 0,
        theirs: clubs.get(club)?.theirs ?? 0,
      };
    });

  return { days, rows };
}
