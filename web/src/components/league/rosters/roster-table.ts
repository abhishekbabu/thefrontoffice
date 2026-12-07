import type { View } from "@effect/ui";
import type { Html } from "@effect/ui/html";
import { RoleChip } from "@/components/league/roles/role-chip";
import { ACT_VARIANTS, actWords, type Act } from "@/components/league/rosters/acts";
import { UntouchableLock, UntouchableToggle } from "@/components/league/untouchables/lock";
import { AsOf } from "@/components/ui/as-of";
import { Badge } from "@/components/ui/badge";
import { DataTable, type SortState } from "@/components/ui/data-table";
import { Meta } from "@/components/ui/label";
import { Hint } from "@/components/ui/overlays/hint";
import { WhereRoom } from "@/components/ui/fit/where-room";
import { Empty } from "@/components/ui/state";
import { dayMonth } from "@/lib/days";
import { toneText } from "@/lib/tone";
import { cn } from "@/lib/utils";
import type { PlayerCard } from "@/lib/types";

/** The order the server is asked for: a column and its direction, or nothing for the competition's own. */
export type Order = { readonly sort?: string; readonly descending?: boolean };

/**
 * A header's sort as the server takes it: no column is the competition's own
 * order, asked for by asking for none — the same entry as every other reader
 * of that order, such as the drawer's untouchable toggle.
 */
export function toOrder(sort: SortState | null): Order {
  return sort === null ? {} : { sort: sort.column, descending: sort.descending };
}

/**
 * A list of players, however it was arrived at.
 *
 * Your squad, somebody else's, and the wire are the same table with different
 * rows — each provider returns the same columns for all three, so the one that
 * knows how to render them is shared rather than written out per panel. The
 * few columns that are more than text say so in `roles`; none is recognised
 * by its name.
 *
 * Ordered by the server, by the one rule a page of the wire is ordered by,
 * so a column sorts alike on every table: the caller holds `sort` and asks
 * again on `onSort`, and its query keeps the rows on screen while the
 * reordered ones arrive, so a click does not blink the table out and back.
 */
export function RosterTable<M, D extends View.Children<M> = [], I extends View.Children<M> = []>(
  h: Html.H<M>,
  {
    players,
    empty,
    onOpen,
    sort,
    onSort,
    detail,
    hints,
    untouchable,
    roster,
    inline,
  }: {
    players: PlayerCard[];
    /** Whether the manager marked a player untouchable: his name carries a lock. */
    untouchable?: ((playerId: string) => boolean) | undefined;
    /**
     * A roster read at a glance: his role and return move into the status
     * cell, the market cell becomes a chip — "Drop" for anyone in `drops` —
     * and, on your own (`lock`), the lock beside each name marks or clears him.
     */
    roster?: { drops: ReadonlySet<string>; lock?: { competition: string; league: string } | undefined } | undefined;
    /** What a column measures, by its heading, where the heading alone would mislead. */
    hints?: Record<string, string> | undefined;
    /** A control beside his name, on the row's one line: a watch star. */
    inline?: ((player: PlayerCard) => I) | undefined;
    /** A line under a row, for what a caller has to say about that player. */
    detail?: ((player: PlayerCard) => D | null) | undefined;
    empty: { title: string; detail?: string | undefined };
    onOpen?: ((playerId: string) => M) | undefined;
    /** The order the server was asked for; a click asks it again. */
    sort: SortState | null;
    onSort: (next: SortState | null) => M;
  },
) {
  if (players.length === 0) return Empty(h, { title: empty.title, detail: empty.detail });

  // A column is a figure where the provider sent the number behind it: that
  // is what sorts it as one, and what aligns it like one — unless its role
  // says it reads as words, as an Opponent sorted by how soft it is does.
  const numeric = new Set(players.flatMap((p) => Object.keys(p.values).filter((column) => !p.roles[column])));

  return DataTable(h, {
    rows: players,
    numeric,
    priority: foldOrder(players[0]!, numeric),
    sort,
    onSort,
    onSelect: onOpen && ((row: PlayerCard) => onOpen(row.player_id)),
    detail,
    hints,
    render: (column, value, row) => {
      const role = row.roles[column];
      // A cell that abbreviates something says it in full on hover and focus.
      const note = row.notes[column];
      // One hint per cell of the table: the row and its column name it.
      const key = `${row.player_id}:${column}`;

      // The status in the platform's own words; whether it rules him out is the provider's to say.
      if (role === "status") {
        const badge = value && Badge(h, { variant: row.ruled_out ? "fail" : "warn", appearance: "status" }).children(value);

        const status = badge && note ? Hint(h, { key, props: { label: note, name: `${value}: ${note}` }, slots: { content: badge } }) : badge;

        if (!roster) return status || undefined;

        // At a glance: when he is back, and the role a teammate's absence gives or costs him.
        const back = value && row.expected_return?.day ? `~${dayMonth(row.expected_return.day)}` : "";

        return h.span
          .class("flex min-w-0 max-w-full items-center gap-1")
          .children(status, back && Meta(h).children(back), row.dependence && RoleChip(h, { id: row.player_id, role: row.dependence, short: true }));
      }

      // A strong call on his price, or a release the week's to-do list would make; nothing for a lean.
      if (role === "market") {
        const act: Act | null = roster?.drops.has(row.player_id) ? "drop" : value && row.market && row.market.call !== "hold" ? row.market.call : null;

        if (act === null) return "";

        const words = actWords(act, row.market);

        const chip = Badge(h, { variant: ACT_VARIANTS[act], appearance: "pill" }).children(words);

        const said = act === "drop" ? "The week's to-do list drops him" : note;

        return said ? Hint(h, { key, props: { label: said, name: `${words}: ${said}` }, slots: { content: chip } }) : chip;
      }

      // His name, a lock where he is untouchable, whose absence his role hangs on, and the day a stale line was printed.
      if (role === "player") {
        const locked = untouchable?.(row.player_id) ?? false;

        const chip = !roster && row.dependence;

        const lock = roster?.lock
          ? UntouchableToggle(h, { key: `lock-${row.player_id}`, props: { ...roster.lock, player: row.player_id } })
          : locked && UntouchableLock(h, row.player_id);

        const beside = inline?.(row);

        const name = h.span.class("block min-w-0 truncate font-medium").children(value);

        if (!lock && !chip && !row.as_of && !beside?.length) return name;

        // A row read from a copy older than it stays fresh says the day its figures were printed.
        return h.span
          .class("flex min-w-0 items-center gap-1.5")
          .children(
            name,
            lock,
            beside,
            // The status cell's few words, as Roster and Trends say it, and the day a stale line was printed:
            // shown where the name leaves room for them whole, its drawer saying both either way.
            (chip || row.as_of) &&
              WhereRoom(h, [chip && RoleChip(h, { id: row.player_id, role: chip, short: true }), row.as_of && AsOf(h, row.as_of)]),
          );
      }

      if (role === "slot") return Meta(h).children(value);

      // A toned cell, an Opponent against a soft defense, says so in its text too.
      const tone = row.tones[column];
      // Words give way only where the table would not fit otherwise (`ui/fit/columns.ts`), the reading in its hint.
      // A figure never does, and keeps to its column's right edge with its heading: inline, as a number reads.
      const figure = numeric.has(column);
      const shown = h.span.class(cn(!figure && "block max-w-full truncate", tone && toneText(tone))).children(value);

      if (note)
        return Hint(h, {
          key,
          props: { label: note, name: `${value}: ${note}`, dotted: true, class: figure ? undefined : "block min-w-0 max-w-full" },
          slots: { content: shown },
        });

      return tone ? shown : undefined;
    },
  });
}

/**
 * Which columns may fold away on a laptop, the first to go first: the words
 * that describe a player (his team, his slot, his schedule) rather than a
 * figure, a status or a call, from the right, so what he plays goes last —
 * never his name. Folded, they are said beside his name.
 */
export function foldOrder(row: PlayerCard, numeric: ReadonlySet<string>): Record<string, number> {
  const words = Object.keys(row.columns)
    .slice(1)
    .filter((column) => !numeric.has(column) && (row.roles[column] === undefined || row.roles[column] === "slot"));

  return Object.fromEntries(words.reverse().map((column, i) => [column, i + 1]));
}

/** The name a row goes by: its player column, or its id where it has none. */
export function playerName(card: PlayerCard): string {
  const column = Object.keys(card.roles).find((key) => card.roles[key] === "player");

  return (column && card.columns[column]) || card.player_id;
}
