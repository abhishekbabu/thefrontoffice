/**
 * When the hurt come back: the roster's own injured players by day, and under
 * each player every teammate out whom his role hangs on, with whether he gains
 * or loses work when each returns. Read off the rows' `expected_return` and
 * `dependences` alone, so any competition that sends them gets the card and one
 * that sends neither does not.
 */
import type { Html } from "@effect/ui/html";
import { PlanDrop } from "@/components/league/roles/plans";
import { surname, type RoleDependence } from "@/components/league/roles/role-chip";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { ListCard, ListHeading, ListRow } from "@/components/ui/list";
import { dayLabel, dayNumber } from "@/lib/days";
import type { PlayerCard } from "@/lib/types";

/** One of yours a return moves: his id, and his name in full. */
type Moved = { readonly id: string; readonly name: string };

/** One of yours due back, and the others of yours his return moves. */
type Return = {
  readonly name: string;
  /** His row, to open. */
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

/** One teammate out whom a player of yours hangs on, and what his return does to that player's role. */
type Mate = {
  readonly name: string;
  readonly day: string | null;
  readonly firm: boolean;
  /** 'loses': the player is boosted now and loses work when he is back; 'gains': the player needs him. */
  readonly effect: "loses" | "gains";
};

/** A player of yours and every teammate out whom his role hangs on, soonest back first. */
type Hanging = { readonly player: Moved; readonly mates: readonly Mate[] };

/** His name, from whichever column the row says holds it. */
function nameOf(row: PlayerCard): string {
  const column = Object.keys(row.roles).find((c) => row.roles[c] === "player");

  return (column && row.columns[column]) || row.player_id;
}

/** Soonest first, undated last. */
function order(a: string | null, b: string | null): number {
  if (a === null) return b === null ? 0 : 1;

  return b === null ? -1 : dayNumber(a) - dayNumber(b);
}

/** Whether a role is one a teammate's return moves: he is out, and the player gains or loses by him. */
const moving = (role: RoleDependence) => !role.back && role.direction !== "behind";

/** Each day one of yours is due back, soonest first, then those with no date; nobody where nobody is out. */
export function returnCalendar(players: readonly PlayerCard[]): ReturnDay[] {
  const found = new Map<string, Return & { day: string | null }>();

  for (const row of players) {
    const back = row.expected_return;

    if (!back) continue;

    found.set(row.player_id, { name: nameOf(row), open: row.player_id, firm: back.firm, day: back.day, loses: [], gains: [] });
  }

  // A teammate a role hangs on who is yours too is one entry, on his own row.
  for (const row of players) {
    const mine = { id: row.player_id, name: nameOf(row) };

    for (const role of row.dependences.filter(moving)) {
      for (const mate of role.teammates) {
        const entry = found.get(mate.player_id);

        if (!entry) continue;

        found.set(mate.player_id, {
          ...entry,
          loses: role.direction === "boosted" ? [...entry.loses, mine] : entry.loses,
          gains: role.direction === "leans" ? [...entry.gains, mine] : entry.gains,
        });
      }
    }
  }

  const days = new Map<string | null, Return[]>();

  for (const { day, ...entry } of found.values()) days.set(day, [...(days.get(day) ?? []), entry]);

  return [...days.entries()].map(([day, returns]) => ({ day, returns })).sort((a, b) => order(a.day, b.day));
}

/**
 * Every teammate out whom a role on the roster hangs on, grouped under the player it moves: each of his roles,
 * not only the one his chip shows. A teammate who is yours too is on his own row instead.
 */
export function hangingOn(players: readonly PlayerCard[]): Hanging[] {
  const yours = new Set(players.map((row) => row.player_id));

  return players.flatMap((row) => {
    const seen = new Set<string>();

    const mates: Mate[] = [];

    for (const role of row.dependences.filter(moving)) {
      for (const mate of role.teammates) {
        const key = mate.player_id || mate.name;

        if (yours.has(mate.player_id) || seen.has(key)) continue;

        seen.add(key);

        mates.push({
          name: mate.name,
          day: mate.expected_return?.day ?? null,
          firm: mate.expected_return?.firm ?? false,
          effect: role.direction === "boosted" ? "loses" : "gains",
        });
      }
    }

    if (mates.length === 0) return [];

    return [{ player: { id: row.player_id, name: nameOf(row) }, mates: mates.sort((a, b) => order(a.day, b.day)) }];
  });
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
 * The calendar as a card: your hurt players by day, then under each player of yours every teammate out whom his
 * role hangs on. Nothing where nobody is out. Given `plan` — the league, on your own roster — each dated return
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
  const hanging = hangingOn(players);

  if (days.length === 0 && hanging.length === 0) return null;

  const mates = new Set(hanging.flatMap((group) => group.mates.map((mate) => mate.name)));
  const count = days.reduce((total, day) => total + day.returns.length, 0) + mates.size;

  const planned = (loser: Moved, day: string, returning: string) =>
    plan !== undefined &&
    PlanDrop(h, {
      key: `plan-${loser.id}-${day}-${returning}`,
      props: { ...plan, draft: { day, drop_id: loser.id, drop_name: loser.name, returning } },
    });

  // An estimate its source leaves open says so in words, not only in the hue.
  const unsure = (day: string | null, firm: boolean) =>
    day !== null && !firm && Badge(h, { variant: "warn", appearance: "pill", class: "shrink-0" }).children("unsure");

  const opener = (id: string, name: string) =>
    h.button
      .attrs({ type: "button" })
      .class("font-medium hover:underline focus-visible:underline")
      .on("click", onOpen(id))
      .children(name);

  return ListCard(h, {
    title: "Returns",
    count: `${count} out`,
    children: [
      ...days.flatMap((day) =>
        day.returns.map((entry, i) =>
          ListRow(h)
            .key(`${day.day ?? "undated"}:${entry.name}`)
            .children(
              Label(h, { class: "w-24 shrink-0" }).children(i === 0 ? (day.day ? dayLabel(day.day) : "No date") : ""),
              h.span
                .class("min-w-0 flex-1 truncate")
                .children(
                  opener(entry.open, entry.name),
                  effect(entry) && h.span.class("text-muted-foreground").children(` — ${effect(entry)}`),
                ),
              unsure(day.day, entry.firm),
              day.day !== null && entry.loses.map((loser) => planned(loser, day.day!, entry.name)),
            ),
        ),
      ),
      ...hanging.flatMap((group) => [
        ListHeading(h)
          .key(`hangs:${group.player.id}`)
          .children(opener(group.player.id, `${group.player.name} hangs on`)),
        ...group.mates.map((mate) =>
          ListRow(h)
            .key(`hangs:${group.player.id}:${mate.name}`)
            .children(
              Label(h, { class: "w-24 shrink-0" }).children(mate.day ? dayLabel(mate.day) : "No date"),
              h.span
                .class("min-w-0 flex-1 truncate")
                .children(
                  h.span.class("font-medium").children(mate.name),
                  h.span
                    .class("text-muted-foreground")
                    .children(` — ${surname(group.player.name)} ${mate.effect === "loses" ? "loses work" : "gains"}`),
                ),
              unsure(mate.day, mate.firm),
              mate.day !== null && mate.effect === "loses" && planned(group.player, mate.day, mate.name),
            ),
        ),
      ]),
    ],
  });
}
