import type { Html } from "@effect/ui/html";
import { pressable } from "@/lib/motion/press";
import { cn } from "@/lib/utils";

/**
 * The name the browser morphs a choice's marker under, from the option it
 * left to the one picked (`::view-transition-group` in index.css). The update
 * that changes the choice asks for the morph with
 * `$.viewTransition([MARKER])`; one marker per `group` shows at a time, so
 * two rows on a page never trade theirs.
 */
export const MARKER = "marker";

export const markerName = (group: string) => `${MARKER}-${group}`;

/**
 * A row of tabs or modes, as every one draws it: it wraps, never scrolls.
 *
 * A row that scrolled sideways on a phone hid its last destinations past the
 * edge, with nothing to say they were there — "Schedule grid" cut in half and
 * Planner gone, "Fits needs | Value | St" with three views out of sight. A
 * destination is never hidden: a tab that does not fit goes to the next line,
 * and a label with a `short` form uses it on a phone, so it rarely has to.
 */
export const TAB_ROW = "flex min-w-0 flex-wrap items-center gap-1";

/** One tab's look, chosen or not: the same in a page's modes, the League tabs and a card's views. */
export function tabClass(chosen: boolean) {
  return cn(
    "relative isolate flex shrink-0 items-center justify-center whitespace-nowrap rounded-md px-3 py-1.5 text-[13px] font-medium max-md:min-h-11 max-md:min-w-11",
    pressable,
    chosen ? "text-foreground" : "text-muted-foreground hover:bg-muted",
  );
}

/** A tab's words: its `short` form on a phone where it has one, its whole label to a screen reader always. */
export function tabLabel<M>(h: Html.H<M>, { label, short }: { label: string; short?: string | undefined }) {
  if (!short) return label;

  return [h.span.key("long").class("max-sm:sr-only").children(label), h.span.key("short").attrs({ class: "sm:hidden", "aria-hidden": "true" }).children(short)];
}

/**
 * A row of tabs: which part of a page is shown.
 *
 * Quieter than a `ToggleChip`, which filters what a list holds; a tab changes
 * what the page shows. The chosen tab's ground slides to the next one picked,
 * so the eye follows the choice rather than finding it again.
 */
export function Tabs<M, T extends string>(
  h: Html.H<M>,
  {
    group,
    tabs,
    current,
    onPick,
    class: extra,
  }: {
    /** Which row of tabs this is, unique on the page. */
    group: string;
    tabs: { id: T; label: string; short?: string | undefined }[];
    current: T | undefined;
    onPick: (id: T) => M;
    class?: string | undefined;
  },
) {
  return h.div.attrs({ class: cn(TAB_ROW, extra), role: "tablist" }).children(
    tabs.map((t) =>
      h.button
        .key(t.id)
        .attrs({ type: "button", role: "tab", "aria-selected": t.id === current ? "true" : "false", class: tabClass(t.id === current) })
        .on("click", onPick(t.id))
        .on("keydown", () => undefined)
        .children(
          t.id === current &&
            h.span
              .attrs({ "aria-hidden": "true", class: "absolute inset-0 -z-10 rounded-md bg-secondary [view-transition-class:marker]" })
              .style({ viewTransitionName: markerName(group) }),
          tabLabel(h, t),
        ),
    ),
  );
}
