/**
 * A filter of one choice among a few: chips on a wider screen, a `Select` on
 * a phone.
 *
 * As chips, a wire's needs and positions wrapped to three rows on a phone,
 * pushing the list itself below the fold, and as a row that scrolled they hid
 * the chips past the edge. A list to pick from is one control a finger's
 * height, beside its label, and says the choice in its own words.
 */
import type { Html } from "@effect/ui/html";
import { Meta } from "@/components/ui/label";
import { Select } from "@/components/ui/controls/select";
import { ToggleChip } from "@/components/ui/controls/toggle";

export function ChoiceFilter<M>(
  h: Html.H<M>,
  {
    label,
    group,
    choices,
    current,
    onToggle,
    onPick,
    anyLabel,
  }: {
    /** What the choices are, said before them: "Need", "Pos". Empty for none. */
    label: string;
    /** The chips' group, for their marker to slide between (`controls/toggle.ts`). */
    group: string;
    choices: readonly string[];
    /** The one chosen, or "" for none. */
    current: string;
    /** A chip pressed: chooses it, or clears it where it was the one chosen. */
    onToggle: (choice: string) => M;
    /** A choice picked from the list, "" for none. */
    onPick: (choice: string) => M;
    /** What the list says for no choice: "Any need". */
    anyLabel: string;
  },
) {
  return h.span.key(group).class("contents").children(
    h.span.class("flex flex-wrap items-center gap-2 max-md:hidden").children(
      label && Meta(h).children(label),
      ...choices.map((choice) =>
        ToggleChip(h, { pressed: current === choice, onClick: onToggle(choice), group, class: "font-mono text-[11px] uppercase tracking-[0.06em]" })
          .key(`${group}-${choice}`)
          .children(choice),
      ),
    ),
    Select(h, {
      label: label || anyLabel,
      value: current,
      choices: choices.map((choice) => ({ value: choice, label: label ? `${label} ${choice}` : choice })),
      empty: anyLabel,
      onPick,
      // A list of its own width, so a search beside it keeps its line and the two lists share the next.
      class: "min-w-0 flex-[1_1_8rem] md:hidden",
    }),
  );
}
