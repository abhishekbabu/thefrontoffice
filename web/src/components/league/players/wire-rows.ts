/**
 * The wire's rows as the Players table shows them: one line each.
 *
 * What an add is for sits in a column of its own beside the name rather than
 * on a second line under it, and the columns that only break a figure down —
 * a category league's categories — fold away until asked for, so the table
 * fits a laptop's width with the minutes, rostered share, status and playoff
 * games still in view.
 */
import { pickupLabel } from "@/components/league/moves/marks";
import type { PlayerCard } from "@/lib/types";

/** The column that says what an add of him is for. */
export const ADD_AS = "Add as";

/**
 * `card` as a one-line row: his "Add as" right after his name, where any row
 * of the page has one (`marked`), its claim window on hover; the `folded`
 * columns left out.
 */
export function wireRow(card: PlayerCard, { folded, marked }: { folded: ReadonlySet<string>; marked: boolean }): PlayerCard {
  const columns: PlayerCard["columns"] = {};
  const notes = { ...card.notes };

  Object.entries(card.columns).forEach(([column, value], i) => {
    if (!folded.has(column)) columns[column] = value;

    if (i === 0 && marked) columns[ADD_AS] = card.pickup ? pickupLabel(card.pickup) : "";
  });

  if (marked && card.claim) notes[ADD_AS] = card.claim.label;

  return { ...card, columns, notes };
}

/** The column of `card` that holds `role`, where it has one. */
export function cellOf(card: PlayerCard, role: PlayerCard["roles"][string]): string | undefined {
  const column = Object.keys(card.roles).find((key) => card.roles[key] === role);

  return column === undefined ? undefined : card.columns[column];
}
