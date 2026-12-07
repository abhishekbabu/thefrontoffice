/**
 * A roster on a phone: the players to act on first, then who starts, who sits
 * and who is out, a line each. The stat columns stay with the wide table; each
 * line keeps what decides a move — his figure, his run, and when he is back.
 */
import type { Html } from "@effect/ui/html";
import { ACT_VARIANTS, ACT_WORDS } from "@/components/league/rosters/acts";
import { roleShort } from "@/components/league/roles/role-chip";
import { actOn, backBy, grouped } from "@/components/league/rosters/compact";
import { playerName } from "@/components/league/rosters/roster-table";
import { UntouchableLock } from "@/components/league/untouchables/lock";
import { Badge } from "@/components/ui/badge";
import { Meta } from "@/components/ui/label";
import { ListCard, ListHeading, ListRow } from "@/components/ui/list";
import type { PlayerCard } from "@/lib/types";

/** Which way his run goes, in the line's text as well as its figure. */
const ARROWS = { up: " ↑", down: " ↓", flat: "" } as const;

/** One player as a line: name and lock, then his status, return and role, and the figures a move turns on. */
function Line<M>(
  h: Html.H<M>,
  row: PlayerCard,
  { onOpen, locked }: { onOpen: (id: string) => M; locked: (id: string) => boolean },
) {
  const status = Object.keys(row.roles).find((column) => row.roles[column] === "status");

  const said = [status ? row.columns[status] : "", backBy(row), row.dependence ? roleShort(row.dependence) : ""]
    .filter(Boolean)
    .join(" · ");

  const run = row.market ? `${row.market.recent.toFixed(1)}${ARROWS[row.market.trend]}` : "";

  return ListRow(h, { onClick: onOpen(row.player_id), class: "items-center" })
    .key(row.player_id)
    .children(
      h.span.class("min-w-0 flex-1 truncate").children(
        h.span.class("font-medium").children(playerName(row)),
        locked(row.player_id) && h.span.class("ml-1 inline-flex align-middle").children(UntouchableLock(h, `phone-${row.player_id}`)),
        said && h.span.class("block truncate text-[12px] text-muted-foreground").children(said),
      ),
      run && Meta(h, { class: "shrink-0 tabular-nums" }).children(run),
    );
}

/**
 * The phone's roster: an "Act on" list where there is anything to act on,
 * then Starting, Bench and Out. `drops` are the players the week's to-do list
 * would release.
 */
export function GroupedRoster<M>(
  h: Html.H<M>,
  {
    players,
    drops,
    onOpen,
    locked,
  }: {
    players: readonly PlayerCard[];
    drops: ReadonlySet<string>;
    onOpen: (id: string) => M;
    locked: (id: string) => boolean;
  },
) {
  const acts = actOn(players, drops);

  const groups = grouped(players);

  const sections = [
    ["Starting", groups.starting],
    ["Bench", groups.bench],
    ["Out", groups.out],
  ] as const;

  return h.div.class("flex flex-col gap-4").children(
    acts.length > 0 &&
      ListCard(h, {
        title: "Act on",
        count: String(acts.length),
        children: acts.map((act) =>
          ListRow(h, { onClick: onOpen(act.id), class: "items-center" })
            .key(`act-${act.id}`)
            .children(
              Badge(h, { variant: ACT_VARIANTS[act.act], appearance: "pill", class: "shrink-0" }).children(ACT_WORDS[act.act]),
              h.span.class("min-w-0 flex-1 truncate font-medium").children(act.name),
              act.why && Meta(h, { class: "shrink-0 tabular-nums" }).children(act.why),
            ),
        ),
      }),
    ListCard(h, {
      title: "Roster",
      count: String(players.length),
      children: sections.flatMap(([title, rows]) =>
        rows.length === 0
          ? []
          : [
              ListHeading(h)
                .key(`group-${title}`)
                .children(`${title} · ${rows.length}`),
              ...rows.map((row) => Line(h, row, { onOpen, locked })),
            ],
      ),
    }),
  );
}
