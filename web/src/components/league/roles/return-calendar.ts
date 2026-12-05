/**
 * When the hurt come back, by day: the roster's own injured players, and the
 * teammates its players' roles hang on, with who gains and who loses when each
 * returns. Read off the rows' `expected_return` and `dependence` alone, so any
 * competition that sends them gets the card and one that sends neither does not.
 */
import type { Html } from "@effect/ui/html";
import { PlanDrop } from "@/components/league/roles/plans";
import { surname, type RoleDependence } from "@/components/league/roles/role-chip";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { ListCard, ListRow } from "@/components/ui/list";
import { dayLabel, dayNumber } from "@/lib/days";
import type { PlayerCard } from "@/lib/types";

/** One of yours a return moves: his id, and his name in full. */
export type Moved = { readonly id: string; readonly name: string };

/** One return on the calendar: a player of yours, or a teammate one of yours hangs on. */
export type Return = {
  /** Who comes back, as the row or the role names him. */
  readonly name: string;
  /** The row to open: him where he is yours, else the player his return moves. */
  readonly open: string;
  /** Whether the source stands by the day: an estimate it leaves open reads as one. */
  readonly firm: boolean;
  /** Yours whose role shrinks when he is back: the boosted, now behind him. */
  readonly loses: readonly Moved[];
  /** Yours whose role grows when he is back: those who need him. */
  readonly gains: readonly Moved[];
};

/** The returns due on one day; `day` null for those no source dates. */
export type ReturnDay = { readonly day: string | null; readonly returns: readonly Return[] };

/** His name, from whichever column the row says holds it. */
function nameOf(row: PlayerCard): string {
  const column = Object.keys(row.roles).find((c) => row.roles[c] === "player");

  return (column && row.columns[column]) || row.player_id;
}

/** Each day someone is due back, soonest first, then those with no date; nobody where nobody is out. */
export function returnCalendar(players: readonly PlayerCard[]): ReturnDay[] {
  const found = new Map<string, Return & { day: string | null }>();

  for (const row of players) {
    const back = row.expected_return;

    if (!back) continue;

    found.set(`p:${row.player_id}`, {
      name: nameOf(row),
      open: row.player_id,
      firm: back.firm,
      day: back.day,
      loses: [],
      gains: [],
    });
  }

  for (const row of players) {
    const role: RoleDependence | null = row.dependence;

    if (!role || role.back) continue;

    const mine = { id: row.player_id, name: nameOf(row) };

    for (const mate of role.teammates) {
      const key = mate.player_id ? `p:${mate.player_id}` : `n:${mate.name}`;

      const entry = found.get(key) ?? {
        name: mate.name,
        open: row.player_id,
        firm: mate.expected_return?.firm ?? false,
        day: mate.expected_return?.day ?? null,
        loses: [],
        gains: [],
      };

      found.set(key, {
        ...entry,
        loses: role.direction === "boosted" ? [...entry.loses, mine] : entry.loses,
        gains: role.direction === "leans" ? [...entry.gains, mine] : entry.gains,
      });
    }
  }

  const days = new Map<string | null, Return[]>();

  for (const { day, ...entry } of found.values()) days.set(day, [...(days.get(day) ?? []), entry]);

  return [...days.entries()]
    .map(([day, returns]) => ({ day, returns }))
    .sort((a, b) => (a.day === null ? 1 : b.day === null ? -1 : dayNumber(a.day) - dayNumber(b.day)));
}

const named = (moved: readonly Moved[]) => moved.map((m) => surname(m.name)).join(", ");

/** What his return does to yours, in words: "Reaves loses work", "Hachimura gains". */
function effect(entry: Return): string {
  return [
    entry.loses.length ? `${named(entry.loses)} ${entry.loses.length === 1 ? "loses" : "lose"} work` : "",
    entry.gains.length ? `${named(entry.gains)} ${entry.gains.length === 1 ? "gains" : "gain"}` : "",
  ]
    .filter(Boolean)
    .join(" · ");
}

/**
 * The calendar as a card; nothing where nobody on the roster, or whom it hangs
 * on, is out. Given `plan` — the league, on your own roster — each dated return
 * that costs one of yours work offers to plan his drop for that day.
 */
export function ReturnCalendar<M>(
  h: Html.H<M>,
  {
    players,
    onOpen,
    plan,
  }: {
    players: readonly PlayerCard[];
    onOpen: (id: string) => M;
    plan?: { competition: string; league: string } | undefined;
  },
) {
  const days = returnCalendar(players);

  if (days.length === 0) return null;

  const count = days.reduce((total, day) => total + day.returns.length, 0);

  return ListCard(h, {
    title: "Returns",
    count: `${count} out`,
    children: days.flatMap((day) =>
      day.returns.map((entry, i) =>
        ListRow(h)
          .key(`${day.day ?? "undated"}:${entry.name}`)
          .children(
            Label(h, { class: "w-24 shrink-0" }).children(i === 0 ? (day.day ? dayLabel(day.day) : "No date") : ""),
            h.span.class("min-w-0 flex-1 truncate").children(
              h.button
                .attrs({ type: "button" })
                .class("font-medium hover:underline focus-visible:underline")
                .on("click", onOpen(entry.open))
                .children(entry.name),
              effect(entry) && h.span.class("text-muted-foreground").children(` — ${effect(entry)}`),
            ),
            // An estimate its source leaves open says so in words, not only in the hue.
            day.day !== null &&
              !entry.firm &&
              Badge(h, { variant: "warn", appearance: "pill", class: "shrink-0" }).children("unsure"),
            plan !== undefined &&
              day.day !== null &&
              entry.loses.map((loser) =>
                PlanDrop(h, {
                  key: `plan-${loser.id}-${day.day}`,
                  props: {
                    ...plan,
                    draft: { day: day.day!, drop_id: loser.id, drop_name: loser.name, returning: entry.name },
                  },
                }),
              ),
          ),
      ),
    ),
  });
}
