/**
 * A stepper's label on a phone: one short line between its arrows, so a
 * week's stepper and a day's fit beside the league's name at 390px rather
 * than stacking. Where the step shown is not the current one, the label is the
 * way back to it, said by its name and marked by the arrow beside it.
 */
import type { Html } from "@effect/ui/html";
import { Icon } from "@/components/ui/icon";
import { pressable } from "@/lib/motion/press";
import { cn } from "@/lib/utils";

/** What a round is called in a few letters: "Wk" for a week, a gameweek "GW". */
export function shortWord(word: string): string {
  const initial = /^(\w)\w+week$/i.exec(word)?.[1];

  return initial === undefined ? "Wk" : `${initial.toUpperCase()}W`;
}

/** `back`: where the label leads when the step shown is not the current one, and what it says it does. */
export function PhoneLabel<M>(h: Html.H<M>, { text, back }: { text: string; back: { label: string; to: M } | null }) {
  const line = "flex h-8 min-w-11 items-center justify-center gap-0.5 px-0.5 font-mono text-[12px] whitespace-nowrap tabular-nums md:hidden";

  return back === null
    ? h.span.attrs({ class: line, "aria-live": "polite" }).children(text)
    : h.button
        .attrs({
          type: "button",
          "aria-label": `${text}. ${back.label}`,
          class: cn(line, "relative rounded-md hover:bg-muted after:absolute after:-inset-y-1.5 after:inset-x-0", pressable),
        })
        .on("click", back.to)
        .children(Icon(h, "undo-2", { class: "size-2.5 text-muted-foreground" }), text);
}
