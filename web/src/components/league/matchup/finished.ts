import type { Html } from "@effect/ui/html";
import { Label } from "@/components/ui/label";
import { pressableRow } from "@/lib/motion/press";
import { toneText } from "@/lib/tone";
import type { Stat, Summary } from "@/lib/types";
import { cn } from "@/lib/utils";

export type WeekResult = NonNullable<Summary["result"]>;

const LETTER: Record<WeekResult["outcome"], string> = { won: "W", lost: "L", drawn: "T" };

const TONE: Record<WeekResult["outcome"], Stat["tone"]> = { won: "good", lost: "warning", drawn: "neutral" };

/**
 * "W by 12", "L 3-6", "W 5-3-1": how a settled week ended, in the letter and
 * the figures it was decided on — the margin of a points week, the tally of a
 * categories one, its level ones only where there are any. Just the letter
 * where it carries neither.
 */
export function resultText(result: WeekResult): string {
  const letter = LETTER[result.outcome];

  if (result.won != null && result.lost != null) {
    return `${letter} ${[result.won, result.lost, ...(result.tied ? [result.tied] : [])].join("-")}`;
  }

  if (result.margin != null && result.margin !== 0) return `${letter} by ${Number(Math.abs(result.margin).toFixed(2))}`;

  return letter;
}

/**
 * The week just played, on one line — "Gameweek 14 · W by 12 ›" — that opens
 * it: what the week before the one being played came to, without its lineups
 * standing between the header and this week's decisions. Said from the week's
 * result where it has one, and otherwise from its own headline (a league with
 * no opponent has points but no result); nothing where it has neither.
 */
export function FinishedWeek<M>(
  h: Html.H<M>,
  { week, word, summary, onOpen }: { week: number; word: string; summary: Summary; onOpen: M },
) {
  const { result } = summary;
  const stats = result ? [] : summary.headline.slice(0, 2);

  if (!result && stats.length === 0) return null;

  const name = `${word.charAt(0).toUpperCase()}${word.slice(1)} ${week}`;

  return h.button
    .attrs({
      type: "button",
      "aria-label": `Open ${name}`,
      class: cn(
        "flex min-h-11 w-full items-center gap-3 rounded-lg border border-border bg-card px-4 text-left font-mono text-[12.5px] hover:bg-muted",
        pressableRow,
      ),
    })
    .on("click", onOpen)
    .children(
      Label(h, { class: "shrink-0" }).children(name),
      h.span.class("flex min-w-0 flex-1 flex-wrap gap-x-3").children(
        result
          ? h.span.attr("class", cn("font-semibold", toneText(TONE[result.outcome], "text-foreground"))).children(resultText(result))
          : stats.map((stat) =>
              h.span
                .key(stat.label)
                .children(
                  h.span.class("text-muted-foreground").children(`${stat.label} `),
                  h.span.attr("class", cn("font-semibold", toneText(stat.tone, "text-foreground"))).children(stat.value),
                ),
            ),
      ),
      h.span.attrs({ "aria-hidden": "true", class: "shrink-0 text-muted-foreground" }).children("›"),
    );
}
