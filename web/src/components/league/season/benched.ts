/**
 * What your lineups left on the bench, one line a week and player, the most first:
 * the few worst in view, the rest behind an expand.
 */
import type { Html } from "@effect/ui/html";
import { ListCard, ListRow } from "@/components/ui/list";
import { Disclosure } from "@/components/ui/overlays/disclosure";
import { CardNote } from "@/components/ui/state";
import type { SeasonLuck } from "@/components/league/season/figures";

type BenchedStart = SeasonLuck["benched"][number];

/** How many rows show before the expand. */
export const SHOWN = 3;

type Unit = NonNullable<SeasonLuck["lineup"]>["unit"];

/** "2 starts", "18.5 pts": what a row or the season lost, in the league's unit. */
export function amount(lost: number, unit: Unit): string {
  if (unit === "starts") return `${Math.round(lost)} start${Math.round(lost) === 1 ? "" : "s"}`;

  return `${lost.toFixed(1)} pts`;
}

/** " · est." where who could start that week was inferred rather than read; empty where it was read. */
export function estimated(row: { inferred: boolean }): string {
  return row.inferred ? " · est." : "";
}

/** "Wk 5 · Tue", "Wk 5 · 2 nights", "Wk 5", "Wk 5 · captain", "Wk 5 · est.": when, as short as it can be said. */
export function when(row: BenchedStart): string {
  const week = `Wk ${row.week}${estimated(row)}`;

  if (row.armband) return `${week} · captain`;

  if (row.day) return `${week} · ${new Date(`${row.day}T12:00:00`).toLocaleDateString([], { weekday: "short" })}`;

  return row.times > 1 ? `${week} · ${row.times} nights` : week;
}

function Row<M>(h: Html.H<M>, row: BenchedStart, unit: Unit) {
  return ListRow(h)
    .key(`${row.week}-${row.player_id}-${row.armband}`)
    .children(
      h.span.class("w-28 shrink-0 font-mono text-[12px] text-muted-foreground").children(when(row)),
      h.span.class("min-w-0 flex-1 truncate text-[13.5px]").children(row.player),
      h.span.class("shrink-0 font-mono text-[12.5px] tabular-nums text-warn").children(`−${amount(row.lost, unit)}`),
    );
}

/**
 * The starts or points left on the bench and the armbands worn by the wrong player, with the categories they
 * cost where weeks are won on categories; gated on the lineups being read at all.
 */
export function BenchCard<M>(h: Html.H<M>, { luck }: { luck: SeasonLuck }) {
  const lineup = luck.lineup;

  if (!lineup) return null;

  const lost = amount(Math.max(0, lineup.best - lineup.scored), lineup.unit);
  const rows = luck.benched;
  const cats = lineup.categories;

  return ListCard(h, {
    title: "Lost to lineups",
    count: cats === null || cats === undefined ? lost : `${lost} · ${cats} cat${cats === 1 ? "" : "s"}`,
    children: [
      rows.length === 0 && CardNote(h).children("Nothing: every lineup was the best it could be."),
      ...rows.slice(0, SHOWN).map((row) => Row(h, row, lineup.unit)),
      rows.length > SHOWN &&
        Disclosure(h, {
          summary: [`All ${rows.length} ›`],
          children: [h.div.class("flex flex-col").children(rows.slice(SHOWN).map((row) => Row(h, row, lineup.unit)))],
        }),
    ],
  });
}
