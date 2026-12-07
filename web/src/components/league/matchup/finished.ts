import type { Html } from "@effect/ui/html";
import { Label } from "@/components/ui/label";
import { pressableRow } from "@/lib/motion/press";
import { toneText } from "@/lib/tone";
import type { Summary } from "@/lib/types";
import { cn } from "@/lib/utils";

/**
 * The week just played, on one line — "Gameweek 14 · Final 42 – 30 ›" — that
 * opens it: what the week before the one being played came to, without its
 * lineups standing between the header and this week's decisions. Its figures
 * are the week's own headline, as its page leads with them; nothing where it
 * has none to say.
 */
export function FinishedWeek<M>(
  h: Html.H<M>,
  { week, word, summary, onOpen }: { week: number; word: string; summary: Summary; onOpen: M },
) {
  const stats = summary.headline.slice(0, 2);

  if (stats.length === 0) return null;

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
        stats.map((stat) =>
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
