/**
 * A table whose columns come from the data.
 *
 * Every competition names its own — FPL sends Price and xGI, football sends Depth —
 * so a client that hard-codes columns has to learn each competition. This reads the
 * keys off the first row and renders whatever arrives, which is also what
 * makes adding a competition a backend change alone.
 */
import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import type { View } from "@effect/ui";
import { Schema } from "effect";
import { Icon } from "@/components/ui/icon";
import { Hint } from "@/components/ui/overlays/hint";
import { Side, Tip } from "@/components/ui/overlays/tooltip";
import { Table, Td, Th } from "@/components/ui/table";
import { FitColumns, foldable } from "@/components/ui/fit/columns";
import { Clickable } from "@/lib/clickable";
import { pressableRow } from "@/lib/motion/press";
import { cn } from "@/lib/utils";

export const SortState = Schema.Struct({ column: Schema.String, descending: Schema.Boolean });

export type SortState = typeof SortState.Type;

const SortHeaderMessage = UiSchema.TaggedEnum({ RequestedOpenTip: {}, RequestedCloseTip: {}, ClickedHeader: {} });

/** `Clicked`: the heading was pressed, to sort by it, reverse it, or clear it. */
const SortHeaderEvents = UiSchema.TaggedEnum({ Clicked: {} });

/**
 * A heading that sorts: its label says which of the three states the next
 * click is, which is not guessable from an arrow. Through the shared tooltip
 * rather than `title`, so it is styled, prompt, and reachable by keyboard.
 */
export const SortHeader = Html.component({
  name: "SortHeader",
  props: Schema.Struct({
    column: Schema.String,
    label: Schema.String,
    side: Side,
    active: Schema.Boolean,
    descending: Schema.Boolean,
    numeric: Schema.Boolean,
    dense: Schema.Boolean,
  }),
  model: Schema.Struct({ tip: Schema.Boolean }),
  message: SortHeaderMessage,
  events: SortHeaderEvents,
  restore: false,
}).make({
  init: () => ({ tip: false }),
  update: {
    RequestedOpenTip: ($) => $.evolve({ tip: true }),
    RequestedCloseTip: ($) => $.evolve({ tip: false }),
    ClickedHeader: ($) => $.emit(SortHeaderEvents.Clicked()),
  },
  view: (h, model) => {
    const { column, label, side, active, descending, numeric, dense } = h.props;

    return Tip(h, {
      key: "tip",
      open: model.tip,
      label,
      side,
      onOpen: SortHeaderMessage.RequestedOpenTip(),
      onClose: SortHeaderMessage.RequestedCloseTip(),
      trigger: (tooltip) =>
        tooltip
          .trigger(
            h.button.attrs({
              type: "button",
              "aria-label": label,
              // px-4 to match a cell's, so a heading sits over its column
              // rather than four pixels inside it. Reversed in a figures
              // column so the label stays flush with the digits under it
              // and the arrow's reserved space falls on the far side.
              class: cn(
                "flex w-full items-center gap-1 py-2 transition-colors hover:text-foreground motion-reduce:transition-none max-md:min-h-11",
                dense ? "px-2" : "px-4",
                numeric && "flex-row-reverse justify-start",
                active && "text-foreground",
              ),
            }),
          )
          .on("click", SortHeaderMessage.ClickedHeader())
          .children(
            // Dense headers are a category's few letters: kept whole, so the browser sizes the column to them.
            // Compact (`data-compact`, index.css), a heading stops widening its column and is cut, its tooltip saying it whole.
            h.span.attrs({ class: cn(!dense && "truncate") || undefined, "data-heading": "" }).children(column),
            // Only the sorted column shows an arrow — one on every header is
            // decoration, one here answers "what am I looking at". The space
            // is kept on all of them regardless, or sorting a column widens it
            // by the width of an arrow.
            h.span
              .attrs({ class: "size-3 shrink-0", "aria-hidden": "true" })
              .children(active && Icon(h, descending ? "arrow-down" : "arrow-up", { class: "size-3" })),
          ),
    });
  },
});

/**
 * Biggest first, then smallest, then back to the order it arrived in.
 *
 * The third click is the one that matters: the order rows come in is an
 * answer of its own — the competition's own ranking, or the lineup in the
 * order it is played — and without a way back the only route to it was to
 * leave the page and return.
 */
export function nextSort(sort: SortState | null, column: string): SortState | null {
  if (sort?.column !== column) return { column, descending: true };

  if (sort.descending) return { column, descending: false };

  return null;
}

/**
 * What a sortable heading's next click does, by the column's whole name: sort
 * it highest first, then lowest first, then clear it. `hints` say first what a
 * column measures, where its name alone would mislead. One wording for every
 * sortable table, so a screen reader hears the same three states everywhere.
 */
export function sortLabel(column: string, sort: SortState | null, hints: Readonly<Record<string, string>> = {}): string {
  const said = hints[column];
  const hint = said ? `${said}. ` : "";

  if (sort?.column !== column) return `${hint}Sort by ${column}, highest first`;

  return hint + (sort.descending ? `Sort by ${column}, lowest first` : `Clear sorting by ${column}`);
}

/**
 * The name column, pinned while the rest of a row scrolls sideways: wherever
 * the table is wider than its card. A phone stacks each row into a card under
 * its name (`data-stack`, index.css), which keeps the name in view without it.
 */
const PINNED_NAME = "md:sticky md:left-0 md:bg-(--surface) md:group-hover:bg-muted";

type Row = { player_id: string; columns: Record<string, string> };

export function DataTable<M, R extends Row, D extends View.Children<M> = [], C extends View.Input<M, any> = string>(
  h: Html.H<M>,
  {
    rows,
    numeric,
    render,
    onSelect,
    sort = null,
    onSort,
    detail,
    hints = {},
    dense,
    priority = {},
  }: {
    rows: R[];
    /** What a column measures, by its heading, where the heading alone would mislead: said on hover. */
    hints?: Record<string, string> | undefined;
    /** Narrow cell padding from the start, however few the columns; any table goes compact once it would not fit. */
    dense?: boolean | undefined;
    /**
     * Columns that may fold away where the table would not fit otherwise, the
     * lowest first; each row's note beside its name then says their values.
     * A column with none never folds.
     */
    priority?: Readonly<Record<string, number>> | undefined;
    /**
     * A full-width line under a row, where there is one. For a note about the
     * row that a cell is too narrow to hold — the model's call on a player —
     * kept beside the row it is about rather than in a list of its own.
     */
    detail?: ((row: R) => D | null) | undefined;
    /** Columns whose values are figures, so they align right like numbers. */
    numeric?: Set<string> | undefined;
    /** Per-column rendering, for the few that are more than text; `undefined` draws the value as it is. */
    render?: ((column: string, value: string, row: R) => C | undefined) | undefined;
    onSelect?: ((row: R) => M) | undefined;
    /** The column currently ordering the rows, where anything is. */
    sort?: SortState | null | undefined;
    /**
     * The message for a header clicked, with null where the click cleared the
     * sort. Its presence is what makes the table sortable. Callers ask the
     * server, which holds the one ordering rule — and on a page of four
     * thousand is the only correct answer, since sorting fifty rows of a
     * ranking answers a different question than sorting the ranking.
     */
    onSort?: ((next: SortState | null) => M) | undefined;
  },
) {
  const columns = rows[0] ? Object.keys(rows[0].columns) : [];
  const isNumeric = (column: string) => numeric?.has(column) ?? false;
  const isActive = (column: string) => sort?.column === column;
  const foldsAny = columns.some((column) => priority[column] !== undefined);

  const heading = (column: string) => {
    if (onSort)
      return SortHeader(h, {
        key: column,
        props: {
          column,
          label: sortLabel(column, sort, hints),
          side: isNumeric(column) ? "left" : "right",
          active: isActive(column),
          descending: sort?.descending ?? false,
          numeric: isNumeric(column),
          dense: dense ?? false,
        },
        onEmit: { Clicked: () => onSort(nextSort(sort, column)) },
      });

    const hint = hints[column];

    if (hint)
      return Hint(h, {
        key: column,
        props: { label: hint, side: isNumeric(column) ? "left" : "right" },
        slots: { content: column },
      });

    return column;
  };

  /** A folding column's cells, shown until the fit folds them (`ui/fit/columns.ts`). */
  const folds = (column: string) => (priority[column] === undefined ? {} : foldable(columns.indexOf(column)));

  /** What a row's folded columns said, for the note beside its name once any fold. */
  const folded = (row: R) =>
    columns
      .filter((column) => priority[column] !== undefined && row.columns[column])
      .map((column) => `${column} ${row.columns[column]}`)
      .join(" · ");

  // `data-stack`: on a phone each row stacks its figures under their labels (index.css).
  // Keyed by its columns, so a different competition or league is fitted anew and a sort never is.
  return Table(h)
    .attr("data-stack", "")
    .key(columns.join("|"))
    .onMount(FitColumns())
    .children(
      h.thead.children(
        h.tr.children(
          columns.map((column) =>
            Th(h, cn(isNumeric(column) && "text-right", dense && "px-2", onSort && "p-0", column === columns[0] && PINNED_NAME))
              .key(column)
              .attrs({ "data-numeric": isNumeric(column) ? "" : undefined, "data-priority": priority[column]?.toString() })
              .style(folds(column))
              .children(heading(column)),
          ),
        ),
      ),
      h.tbody.children(
        rows.flatMap((row) => {
          const note = detail?.(row) ?? null;

          return [
            Clickable(h, "tr", onSelect && onSelect(row), { role: null })
              .key(row.player_id)
              .attr(
                "class",
                cn(
                  "group animate-list-item transition-colors duration-150 hover:bg-muted motion-reduce:transition-none",
                  onSelect && ["cursor-pointer", pressableRow],
                ),
              )
              .children(
                columns.map((column) => {
                  const value = row.columns[column] ?? "";

                  // A row with a note under it ends at the note, not here: a rule
                  // between them reads as two rows rather than one and its note.
                  const first = column === columns[0];
                  const said = folded(row);

                  // Not cut at the cell, which would cut a chip's focus ring too: the fit gives a figure or a
                  // chip its whole width, and only words give way, each truncating itself.
                  return Td(
                    h,
                    cn(
                      "whitespace-nowrap",
                      dense && "px-2",
                      isNumeric(column) && "text-right",
                      note !== null && "border-b-0 pb-1.5",
                      first && PINNED_NAME,
                      first && foldsAny && "relative pr-6",
                    ),
                  )
                    .key(column)
                    .attr("data-label", first ? undefined : column)
                    .style(folds(column))
                    .children(
                      render?.(column, value, row) ?? h.span.class("block truncate").children(value),
                      first &&
                        foldsAny &&
                        said &&
                        h.span
                          .attrs({ "data-fold-note": "", class: "absolute right-1 top-1/2 -translate-y-1/2" })
                          .children(
                            Hint(h, {
                              key: `folded-${row.player_id}`,
                              props: { label: said, name: `More: ${said}`, class: "flex text-muted-foreground" },
                              // Not a plus, which beside a name on the wire reads as "add him".
                              slots: { content: "⋯" },
                            }),
                          ),
                    );
                }),
              ),
            note !== null &&
              h.tr
                .key(`${row.player_id}-detail`)
                .children(
                  h.td
                    .attrs({ colspan: String(columns.length), class: "border-b border-border/45 px-4 pb-3 pt-0" })
                    .children(note),
                ),
          ];
        }),
      ),
    );
}
