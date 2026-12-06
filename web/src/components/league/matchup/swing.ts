import type { Html } from "@effect/ui/html";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { percent, percentPoints, signed } from "@/lib/format";
import type { Summary } from "@/lib/types";

/** The week as margins, as the week's summary carries it. */
export type Contest = NonNullable<Summary["contest"]>;

export type ContestLine = Contest["lines"][number];

/**
 * One day of the week, where a lineup is set by the day: its label, its date, each category's figures on it,
 * and the week's margins as they stood entering it, where the day carries them.
 */
export type SwingDay = { day: string; title: string; lines: Summary["categories"]; contest?: Contest | null };

type Standing = ContestLine["standing"];

const GROUPS: readonly { standing: Standing; word: string; variant: "ok" | "info" | "warn" }[] = [
  { standing: "close", word: "Close", variant: "info" },
  { standing: "safe", word: "Safe", variant: "ok" },
  { standing: "lost", word: "Lost", variant: "warn" },
];

/**
 * The week's margins and what turns them, in whichever form the week is scored:
 * categories grouped close / safe / lost, each close one with the moves that
 * flip it; or one margin of points with the chance to win and the moves that
 * raise it. Read off which fields the contest carries, never the sport.
 *
 * With a `day`, the day's: each category's figures on it, the chances as the
 * week stood entering it (the week's own where the day carries none), and only
 * the moves made for it.
 */
export function Swing<M>(h: Html.H<M>, { contest, day }: { contest: Contest; day?: SwingDay | undefined }) {
  const read = day?.contest ?? contest;
  const shown = day ? { ...read, moves: contest.moves.filter((move) => move.day === day.day) } : contest;

  return Card(h).children(
    CardHeader(h).children(h.span(day ? `Swing · ${day.title}` : "Swing"), h.span(`${percent(read.win)} to win`)),
    !day &&
      contest.games_mine != null &&
      contest.games_theirs != null &&
      h.div
        .class("flex items-baseline gap-3 border-b border-border px-4 py-2 font-mono text-[12.5px]")
        .children(Label(h).children("Games left"), h.span(`${contest.games_mine}–${contest.games_theirs}`)),
    contest.lines.length > 0 ? Categories(h, shown, day) : Points(h, shown),
  );
}

/** A category's figures as the card shows them: the day's where it shows one, else the week's projected end. */
function figures(line: ContestLine, day: SwingDay | undefined): string {
  if (!day) return line.projected_mine && `${line.projected_mine}–${line.projected_theirs}`;

  const on = day.lines.find((found) => found.name === line.name);

  return on && (on.mine || on.theirs) ? `${on.mine || "–"}–${on.theirs || "–"}` : "";
}

function Categories<M>(h: Html.H<M>, contest: Contest, day: SwingDay | undefined) {
  const flippers = (name: string) => contest.moves.filter((move) => move.flips.includes(name)).map((move) => move.title);

  return h.div.class("flex flex-col").children(
    GROUPS.map(({ standing, word, variant }) => {
      const lines = contest.lines.filter((line) => line.standing === standing);

      return (
        lines.length > 0 &&
        h.div
          .key(standing)
          .class("flex flex-col gap-1 border-b border-border px-4 py-2.5 last:border-b-0")
          .children(
            Badge(h, { variant, appearance: "status" }).children(`${word} · ${lines.length}`),
            lines.map((line) => {
              const moves = standing === "close" ? flippers(line.name) : [];

              return h.div
                .key(line.name)
                .class("flex flex-wrap items-baseline gap-x-3 font-mono text-[12.5px]")
                .children(
                  Label(h).children(line.name),
                  figures(line, day) && h.span(figures(line, day)),
                  h.span.class("text-muted-foreground").children(percent(line.win)),
                  line.locked && h.span.class("text-[11px] text-muted-foreground").children("locked"),
                  moves.length > 0 && h.span.class("font-sans text-[12px]").children(moves.join(" · ")),
                );
            }),
          )
      );
    }),
  );
}

function Points<M>(h: Html.H<M>, contest: Contest) {
  const { low, median, high } = contest.margin;

  return h.div.class("flex flex-col gap-1 px-4 py-2.5 font-mono text-[12.5px]").children(
    h.div.class("flex items-baseline gap-3").children(
      Label(h).children("Margin"),
      h.span(signed(median)),
      h.span.class("text-muted-foreground").children(`${signed(low)} to ${signed(high)}`),
    ),
    contest.moves.map((move) =>
      h.div
        .key(move.key)
        .class("flex items-baseline gap-3")
        .children(
          h.span.class("font-sans text-[12px]").children(move.title),
          move.win_change != null && h.span.class("text-ok").children(percentPoints(move.win_change)),
        ),
    ),
  );
}
