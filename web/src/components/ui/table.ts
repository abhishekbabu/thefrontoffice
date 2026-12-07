import type { Html } from "@effect/ui/html";
import { cn } from "@/lib/utils";
import { LABEL } from "@/components/ui/label";

/**
 * Wide tables scroll inside themselves; the page never scrolls sideways.
 *
 * Sideways only: rows rise a few pixels into place as they arrive, and where
 * scrollbars take room (Windows, Linux) that overflow drew a vertical one for
 * the moment, which the column widths, measured then, kept as 15px lost.
 */
export function Table<M>(h: Html.H<M>, extra?: string) {
  return h.table
    .attr("class", cn("w-full border-collapse text-[13px]", extra))
    .forward((table) => h.div.attrs({ class: "w-full overflow-x-auto overflow-y-hidden", "data-scroll-x": "" }).children(table));
}

export function Th<M>(h: Html.H<M>, extra?: string) {
  return h.th.attr("class", cn("whitespace-nowrap border-b border-border px-4 py-2 text-left", LABEL, extra));
}

export function Td<M>(h: Html.H<M>, extra?: string) {
  return h.td.attr("class", cn("border-b border-border/45 px-4 py-2 tabular-nums", extra));
}

/** A pinned cell: it stays put while its row scrolls sideways in the table's own scroller, on the ground it sits on (`--surface`, index.css). A sticky cell already paints over the unpinned ones; no z-index, which would trap a tooltip trigger inside it. */
export const PINNED = "sticky bg-(--surface)";

const REM = /^(\d+(?:\.\d+)?)rem$/;

/**
 * Where each of the first columns sits once pinned: the sum of the declared
 * widths before it — in rem where every one is, else as a `calc()` — so a
 * caller declares widths and never works out a `left` by hand.
 */
export function pinOffsets(widths: readonly string[]): string[] {
  return widths.map((_, i) => {
    const before = widths.slice(0, i);

    if (before.length === 0) return "0px";

    const rems = before.map((width) => REM.exec(width)?.[1]);

    if (rems.every((rem) => rem !== undefined)) return `${rems.reduce((sum, rem) => sum + Number(rem), 0)}rem`;

    return `calc(${before.join(" + ")})`;
  });
}

/** The style that pins column `i` of the first `widths.length`: its offset, and its declared width held. */
export function pinStyle(widths: readonly string[], i: number) {
  const width = widths[i] ?? "auto";

  return { left: pinOffsets(widths)[i] ?? "0px", width, minWidth: width };
}
