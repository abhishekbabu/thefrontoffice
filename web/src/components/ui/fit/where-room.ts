/**
 * Chips beside a name that show whole or not at all: each one that the room
 * left beside the name cannot hold drops out, rather than the name being cut
 * to an initial ("G. behind Tate") or the chip being cut mid-word.
 *
 * The chips wrap onto a second line that is never shown. A first item of no
 * width holds the first line, so even a lone chip too wide for the room wraps
 * away instead of sitting there cut. Every chip is still in the document, so a
 * screen reader hears it, and the row's drawer says it in full. The line is a
 * little taller than a chip, and drawn back by as much, so a focused chip's
 * ring is not cut off.
 */
import type { View } from "@effect/ui";
import type { Html } from "@effect/ui/html";

export function WhereRoom<M, C extends View.Children<M>>(h: Html.H<M>, chips: C) {
  return h.span
    .attrs({
      "data-where-room": "",
      // `-ml-1.5` takes back the gap after the empty first item.
      class: "-my-0.5 -ml-1.5 flex h-6 min-w-0 flex-1 basis-0 flex-wrap items-center gap-x-1.5 overflow-hidden px-0.5",
    })
    .children(h.span.attrs({ class: "h-6 w-0", "aria-hidden": "true" }), chips);
}
