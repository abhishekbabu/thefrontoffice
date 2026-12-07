import type { Html } from "@effect/ui/html";
import { Icon } from "@/components/ui/icon";
import { cn } from "@/lib/utils";

/** One entry of a `Select`: the value it carries and the words it shows. */
export interface SelectChoice {
  readonly value: string;
  readonly label: string;
}

/**
 * A list to pick one from: the roster's team, a player to shop, an offer's
 * sides, a planned drop. The only `<select>` in the app (`no-native-select`).
 *
 * Each was styled where it stood, with the browser's own arrow jammed against
 * the right border and a different padding, width and weight in each. The
 * arrow is drawn here instead, as far from the border as an `Input`'s text is
 * from its edge, with room kept for it so a long name truncates before it.
 *
 * Native rather than a drawn listbox: a phone opens its own picker, and
 * type-ahead, the keyboard and a form's value come with the element.
 *
 * `label` names the control for a screen reader; `empty`, when given, is a
 * first entry carrying no value ("Nobody", "Pick one"). `class` sizes it in
 * its row, on the wrapper that holds the arrow.
 */
export function Select<M>(
  h: Html.H<M>,
  {
    label,
    value,
    choices,
    empty,
    onPick,
    class: extra,
  }: {
    label: string;
    value: string;
    choices: readonly SelectChoice[];
    empty?: string | undefined;
    onPick: (value: string) => M;
    class?: string | undefined;
  },
) {
  return h.div.class(cn("relative min-w-0", extra)).children(
    h.select
      .class(
        "h-9 w-full min-w-0 cursor-pointer appearance-none truncate rounded-md border border-input bg-background pl-3 pr-9 text-[13px] text-foreground max-md:h-11 max-md:text-base focus-visible:border-ring disabled:cursor-not-allowed disabled:opacity-50",
      )
      .attrs({ "aria-label": label })
      .value(value)
      .on("change", ({ value }) => onPick(value))
      .children(
        empty !== undefined && h.option.attrs({ value: "" }).children(empty),
        choices.map((c) => h.option.key(c.value).attrs({ value: c.value }).children(c.label)),
      ),
    Icon(h, "chevron-down", {
      class: "pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground",
    }),
  );
}
