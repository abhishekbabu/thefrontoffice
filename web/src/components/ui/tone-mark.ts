/**
 * A value whose tone means something: coloured, and marked so the meaning does
 * not rest on colour alone — a sign beside it by default ("+" good, "−" a
 * warning), or a word — with an accessible name that says it in full.
 */
import type { Html } from "@effect/ui/html";
import { toneText } from "@/lib/tone";
import type { Stat } from "@/lib/types";
import { cn } from "@/lib/utils";

type Tone = Stat["tone"];

/** The default marks: a sign for good and for a warning, nothing for neutral. */
export const SIGNS: Readonly<Record<Tone, string>> = { good: "+", warning: "−", neutral: "" };

/** No mark at all, where the value is itself a word or letter that says its tone ("right", "W", "soft"). */
export const UNMARKED: Readonly<Record<Tone, string>> = { good: "", warning: "", neutral: "" };

export function ToneMark<M>(
  h: Html.H<M>,
  {
    value,
    tone,
    label,
    marks = SIGNS,
    class: extra,
  }: {
    value: string;
    tone: Tone;
    /** What a screen reader hears in place of the value and its mark. */
    label: string;
    /** The mark for each tone, where a sign would not read: { warning: "hard" }. */
    marks?: Readonly<Record<Tone, string>> | undefined;
    class?: string | undefined;
  },
) {
  const mark = marks[tone];

  return h.span
    .attrs({ "aria-label": label, class: cn(toneText(tone), extra) })
    .children(value, mark && h.sup.attrs({ class: "ml-px", "aria-hidden": "true" }).children(mark));
}
