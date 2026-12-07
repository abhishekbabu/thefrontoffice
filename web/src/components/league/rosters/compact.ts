/**
 * A roster read at a glance: which columns lead, who sits where, and the few
 * players to act on. Read off the rows' own fields — `folded`, `lineup`,
 * `ruled_out`, `market` — so any competition that sends them gets the same
 * page and one that sends none gets the plain table.
 */
import { actWords, type Act } from "@/components/league/rosters/acts";
import { playerName } from "@/components/league/rosters/roster-table";
import { dayMonth } from "@/lib/days";
import type { PlayerCard } from "@/lib/types";

/** The rows with their `folded` columns left out, unless `stats` asks for every column. */
export function shownColumns(players: readonly PlayerCard[], stats: boolean): PlayerCard[] {
  if (stats) return [...players];

  return players.map((row) => {
    if (row.folded.length === 0) return row;

    const folded = new Set(row.folded);

    return { ...row, columns: Object.fromEntries(Object.entries(row.columns).filter(([column]) => !folded.has(column))) };
  });
}

/**
 * The columns a compact table tucks away, each with what its figures cover
 * ("Last 30 days, a game") as its heading's hint — a window that differs from
 * the drawer's season line, so the two never read as a contradiction. Empty
 * where no row folds any: no toggle is offered.
 */
export function folds(players: readonly PlayerCard[]): Record<string, string> {
  return Object.fromEntries(players.flatMap((row) => row.folded.map((column) => [column, row.folded_over])));
}

/** A roster parted as a manager reads it: who starts, who sits, who is out. */
type Groups = { readonly starting: PlayerCard[]; readonly bench: PlayerCard[]; readonly out: PlayerCard[] };

/**
 * Out is anybody ruled out or in a reserve slot; the rest by where the lineup
 * has them. A row with no `lineup` — another manager's, where the platform says
 * nothing — counts as starting, so nobody is dropped from the list.
 */
export function grouped(players: readonly PlayerCard[]): Groups {
  const groups: Groups = { starting: [], bench: [], out: [] };

  for (const row of players) {
    if (row.ruled_out || row.lineup === "reserve") groups.out.push(row);
    else if (row.lineup === "bench") groups.bench.push(row);
    else groups.starting.push(row);
  }

  return groups;
}

export type ActOn = {
  readonly id: string;
  readonly name: string;
  readonly act: Act;
  /** What its chip says (`actWords`). */
  readonly label: string;
  readonly why: string;
};

const ACT_ORDER: Record<Act, number> = { drop: 0, sell_high: 1, buy_low: 2 };

const figure = (value: number) => value.toFixed(1);

/**
 * The players to act on: those the week's to-do list would drop (`drops`),
 * then every strong call (`MarketRead.strong`) — never a lean, so the list
 * stays the two or three that stand out.
 */
export function actOn(players: readonly PlayerCard[], drops: ReadonlySet<string>): ActOn[] {
  const found: ActOn[] = [];

  for (const row of players) {
    const name = playerName(row);
    const market = row.market;
    const run = market ? `${figure(market.season)} → ${figure(market.recent)} ${market.measure}` : "";

    if (drops.has(row.player_id)) {
      found.push({ id: row.player_id, name, act: "drop", label: actWords("drop", market), why: run || "the to-do list drops him" });
    } else if (market?.strong && market.call !== "hold") {
      found.push({ id: row.player_id, name, act: market.call, label: actWords(market.call, market), why: run });
    }
  }

  return found.sort((a, b) => ACT_ORDER[a.act] - ACT_ORDER[b.act]);
}

/** When he is due back, "~2 Jan", where the source dates it; empty otherwise. */
export function backBy(row: PlayerCard): string {
  const day = row.expected_return?.day;

  return day ? `~${dayMonth(day)}` : "";
}
