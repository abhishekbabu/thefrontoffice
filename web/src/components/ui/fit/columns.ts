/**
 * How a data table fits its card on a laptop, decided once from its real
 * content and then held, so that no page has to fit its own.
 *
 * Left to itself the browser sizes a table from the cells it can see, and
 * sorting changes which cells those are: every column shifted a little and the
 * sorted one jumped. And squeezing every column alike to fit, as a fitted
 * roster once did, cut figures (".48") and chips ("Questio") as readily as a
 * long name. So the widths are measured and planned in steps, each only where
 * the one before does not fit:
 *
 * 1. Each column as wide as its widest cell, at the usual padding.
 * 2. Compact (`data-compact`, index.css): narrow padding, and headings that no
 *    longer widen their column, cut instead with the whole name in their tooltip.
 * 3. Text that can give way — a column of plain words or of text drawn to
 *    truncate, never figures or chips — narrows, each toward its floor, in
 *    proportion to what it can give.
 * 4. Columns given a `priority` fold away, lowest first; each row's folded
 *    values are then said in a note beside its name.
 * 5. Past all of that the table scrolls inside its own card, its name pinned.
 *
 * Held as percentages where it fits, so the table follows its card without
 * being measured again; planned again from the same measures when its card's
 * width changes, never re-measured when its rows do.
 */
import { Component, Mount } from "@effect/ui";
import { Effect } from "effect";

export type Measured = {
  /** Its width at the compact padding, its heading not counted. */
  readonly width: number;
  /** Its width at the compact padding with its heading whole: what it takes back first where there is room. */
  readonly head: number;
  /** Whether its cells can give way: words that truncate, not figures or chips. */
  readonly shrinkable: boolean;
  /** The narrowest a shrinkable column goes before the table scrolls instead. */
  readonly floor: number;
  /** Where it may fold away, the lowest first; null where it never does. */
  readonly priority: number | null;
};

export type Plan = { readonly widths: number[]; readonly folded: number[]; readonly scrolls: boolean };

/** Floors: a name keeps a first name and an initial, any other words a word or two. */
export const FLOORS = { name: 144, text: 88 } as const;

const total = (widths: readonly number[]) => widths.reduce((sum, width) => sum + width, 0);

/** Narrow the shrinkable columns to fit `room`, each by its share of what they can give; null where they cannot. */
function shrink(columns: readonly Measured[], widths: readonly number[], room: number): number[] | null {
  const need = total(widths) - room;

  if (need <= 0) return [...widths];

  const give = columns.map((column, i) => (column.shrinkable && widths[i]! > 0 ? Math.max(widths[i]! - column.floor, 0) : 0));
  const slack = total(give);

  if (slack < need) return null;

  return widths.map((width, i) => width - (give[i]! / slack) * need);
}

/**
 * Room left once the columns fit goes first to the headings it cut, so a
 * heading is shortened only where the table has no room for it at all.
 */
function headsWhole(columns: readonly Measured[], widths: readonly number[], room: number): number[] {
  const slack = room - total(widths);
  const short = columns.map((column, i) => (widths[i]! > 0 ? Math.max(column.head - widths[i]!, 0) : 0));
  const owed = total(short);

  if (slack <= 0 || owed === 0) return [...widths];

  const share = Math.min(1, slack / owed);

  return widths.map((width, i) => width + short[i]! * share);
}

/** Steps 3 to 5 for columns already compact: shrink, then fold one at a time, then scroll at the floors. */
export function planColumns(columns: readonly Measured[], room: number): Plan {
  const order = columns
    .flatMap((column, i) => (column.priority === null ? [] : [{ i, priority: column.priority }]))
    .sort((a, b) => a.priority - b.priority)
    .map(({ i }) => i);

  const folded: number[] = [];

  for (;;) {
    const widths = columns.map((column, i) => (folded.includes(i) ? 0 : column.width));

    // Every heading whole while words can give way for it; a heading cut only once they cannot.
    const headed = shrink(
      columns,
      columns.map((column, i) => (folded.includes(i) ? 0 : column.head)),
      room,
    );

    if (headed) return { widths: headed, folded, scrolls: false };

    const fitted = shrink(columns, widths, room);

    if (fitted) return { widths: headsWhole(columns, fitted, room), folded, scrolls: false };

    const next = order[folded.length];

    if (next === undefined)
      return { widths: widths.map((width, i) => (columns[i]!.shrinkable && width > 0 ? Math.min(width, columns[i]!.floor) : width)), folded, scrolls: true };

    folded.push(next);
  }
}

/** The header cells of the table's one header row. */
const headings = (table: HTMLTableElement) => [...(table.tHead?.rows[0]?.cells ?? [])];

/** Whether a cell can give way: plain words, or content drawn to truncate. */
const gives = (cell: HTMLTableCellElement) => cell.children.length === 0 || cell.querySelector(".truncate, [data-clip]") !== null;

type Measures = { readonly natural: number[]; readonly columns: Measured[] };

function measure(table: HTMLTableElement): Measures {
  const cells = headings(table);

  table.style.tableLayout = "auto";

  table.style.minWidth = "";

  // Every column shown to be measured, folded or not.
  for (const [i, cell] of cells.entries()) {
    cell.style.width = "";

    table.style.removeProperty(`--fold-${i}`);
  }

  // A pixel over each, so a width rounded down never cuts the last letter of a figure.
  const natural = cells.map((cell) => Math.ceil(cell.getBoundingClientRect().width) + 1);

  table.dataset.compact = "";

  const compact = cells.map((cell) => Math.ceil(cell.getBoundingClientRect().width) + 1);

  // And compact with each heading whole: what a column asks back before any heading is cut.
  table.dataset.headsWhole = "";

  const heads = cells.map((cell) => Math.ceil(cell.getBoundingClientRect().width) + 1);

  delete table.dataset.headsWhole;

  delete table.dataset.compact;

  const rows = [...(table.tBodies[0]?.rows ?? [])].filter((row) => row.cells.length === cells.length);

  const columns = cells.map((cell, i): Measured => {
    const shrinkable = !cell.hasAttribute("data-numeric") && rows.length > 0 && rows.every((row) => gives(row.cells[i]!));
    const priority = cell.dataset.priority === undefined ? null : Number(cell.dataset.priority);

    return { width: compact[i]!, head: Math.max(heads[i]!, compact[i]!), shrinkable, floor: Math.min(compact[i]!, i === 0 ? FLOORS.name : FLOORS.text), priority };
  });

  return { natural, columns };
}

/** Lay the table out to its plan for `room`: compact or not, which columns fold, each one's width. */
function layOut(table: HTMLTableElement, natural: readonly number[], columns: readonly Measured[], room: number): Plan {
  const cells = headings(table);
  const roomy = total(natural) <= room;
  const plan: Plan = roomy ? { widths: [...natural], folded: [], scrolls: false } : planColumns(columns, room);

  if (roomy) delete table.dataset.compact;
  else table.dataset.compact = "";

  if (plan.folded.length) table.dataset.folding = "";
  else delete table.dataset.folding;

  for (const [i] of cells.entries())
    if (plan.folded.includes(i)) table.style.setProperty(`--fold-${i}`, "none");
    else table.style.removeProperty(`--fold-${i}`);

  const sum = total(plan.widths);

  cells.forEach((cell, i) => {
    const width = plan.widths[i] ?? 0;

    cell.style.width = plan.scrolls ? `${width}px` : `${((width / sum) * 100).toFixed(3)}%`;
  });

  table.style.tableLayout = "fixed";

  table.style.minWidth = plan.scrolls ? `${Math.ceil(sum)}px` : "";

  return plan;
}

/**
 * Lay the table out for its card's `room`, and again a little tighter where
 * the browser held a column wider than planned — a heading's least, a pinned
 * cell's padding — so a plan that fits on paper fits on screen.
 */
function apply(table: HTMLTableElement, natural: readonly number[], columns: readonly Measured[], room: number) {
  // Stacked on a phone (`data-stack`, index.css), every row shows every figure under its label: nothing to fit
  // or fold, and a fold left over from a wider screen would hide a figure the stack has room for.
  if (getComputedStyle(table).display !== "table") {
    delete table.dataset.compact;

    delete table.dataset.folding;

    for (const [i, cell] of headings(table).entries()) {
      cell.style.width = "";

      table.style.removeProperty(`--fold-${i}`);
    }

    table.style.minWidth = "";

    return;
  }

  let target = room;

  for (let i = 0; i < 3; i++) {
    const plan = layOut(table, natural, columns, target);
    const over = table.offsetWidth - room;

    if (plan.scrolls || over <= 0.5) return;

    target -= Math.ceil(over);
  }
}

/** Whether a shown cell's content runs past its column, as content that arrived after the measure can. */
function overrun(table: HTMLTableElement): boolean {
  return [...(table.tBodies[0]?.rows ?? [])].some((row) =>
    [...row.cells].some((cell) => cell.colSpan === 1 && cell.offsetWidth > 0 && cell.scrollWidth > cell.clientWidth + 1),
  );
}

/** The display a foldable column's cells take: a table cell, until its plan folds it (`--fold-i`). */
export const foldable = (i: number) => ({ display: `var(--fold-${i}, table-cell)` });

export const FitColumns = Mount.make("FitColumns", {}, (table: HTMLTableElement) =>
  Effect.gen(function* () {
    const card = table.parentElement;

    if (!card || !table.tHead) return;

    let measures = measure(table);

    if (!total(measures.natural)) return;

    let room = card.clientWidth;

    apply(table, measures.natural, measures.columns, room);

    const refit = () => {
      measures = measure(table);

      apply(table, measures.natural, measures.columns, room);
    };

    const observer = new ResizeObserver(() => {
      if (Math.abs(card.clientWidth - room) < 1) return;

      room = card.clientWidth;

      apply(table, measures.natural, measures.columns, room);
    });

    // A row's content can grow after it was measured — a "Drop" chip once the week's to-do list
    // arrives. Held widths never cut it: a cell that runs past its column has the table measured again.
    let pending = 0;

    const grown = new MutationObserver(() => {
      cancelAnimationFrame(pending);

      pending = requestAnimationFrame(() => {
        if (overrun(table)) refit();
      });
    });

    yield* Effect.acquireRelease(
      Effect.sync(() => {
        observer.observe(card);

        grown.observe(table.tBodies[0] ?? table, { childList: true, subtree: true, characterData: true });
      }),
      () =>
        Effect.sync(() => {
          observer.disconnect();

          grown.disconnect();

          cancelAnimationFrame(pending);
        }),
    );

    // Measured in the fallback font, a table is measured again once the web fonts arrive: wider
    // letters in held widths would run a chip past its column. Once, in the frame they swap in.
    if (document.fonts.status !== "loaded") {
      yield* Effect.promise(() => document.fonts.ready);

      refit();
    }

    yield* Effect.never;
  }).pipe(Effect.as(Component.noop)),
);
