import type { Html } from "@effect/ui/html";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { kickoff } from "@/lib/times";
import type { Match, Slate } from "@/lib/types";
import { cn } from "@/lib/utils";

/** How far above the week's usual day a day must be to read as heavy, or below it as light. */
const HEAVY = 1.25;
const LIGHT = 0.75;

/** One day of the week as the server counts it (`Slate.days`). */
type LineupDay = Slate["days"][number];

/** One day of the week as the grid reads it: the games each lineup can start on it, and how full yours is. */
export interface Day extends LineupDay {
  load: "heavy" | "light" | "";
}

/** When a game is played, as a day: its kickoff in the viewer's zone where known, the day the schedule gives otherwise. */
export const slot = (game: Match) => (game.kickoff ? kickoff(game.kickoff) : game.label);

/**
 * The week's days, each as the server counts it (`Slate.days`): the players
 * of each side who can play, none injured or ruled out, as many as the
 * lineup's slots seat. A day is heavy or light against your own usual day
 * this week, which is what a stream or a benching is weighed against.
 */
export function days(week: readonly LineupDay[]): Day[] {
  const usual = week.reduce((sum, day) => sum + day.yours, 0) / Math.max(week.length, 1);

  return week.map((day) => ({
    ...day,
    load: usual > 0 && day.yours >= usual * HEAVY ? "heavy" : usual > 0 && day.yours <= usual * LIGHT ? "light" : "",
  }));
}

/**
 * Your starts against your opponent's, day by day: where the week's games
 * fall, so a heavy day reads as a full lineup and a light one as a gap to stream into.
 *
 * Each day's lead is said as a signed figure as well as by weight, and a heavy
 * or light day says so in a word, so none of it rests on color.
 */
export function DayGrid<M>(h: Html.H<M>, { lineup }: { lineup: readonly LineupDay[] }) {
  const week = days(lineup);

  return Card(h).children(
    CardHeader(h).children(h.span("Starts by day"), h.span(`${week.length} days`)),
    h.div.class("overflow-x-auto").children(
      h.table.class("w-full border-collapse text-[13px] tabular-nums").children(
        h.thead.children(
          h.tr.children(
            h.th.attrs({ scope: "col", class: "w-14 px-4 py-2 text-left" }).children(Label(h).children("Day")),
            week.map((day) => {
              const [weekday, ...date] = day.label.split(" ");

              return h.th
                .key(day.label)
                .attrs({ scope: "col", class: "min-w-14 px-2 py-2 text-center font-normal" })
                .children(
                  Label(h, { as: "div" }).children(weekday ?? ""),
                  h.div.class("font-mono text-[11px] text-muted-foreground").children(date.join(" ")),
                );
            }),
          ),
        ),
        h.tbody.children(
          [
            { label: "You", pick: (day: Day) => String(day.yours) },
            { label: "Opp", pick: (day: Day) => String(day.theirs) },
            { label: "±", pick: (day: Day) => signed(day.yours - day.theirs) },
          ].map((line) =>
            h.tr
              .key(line.label)
              .class("border-t border-border")
              .children(
                h.th.attrs({ scope: "row", class: "px-4 py-2 text-left" }).children(Label(h).children(line.label)),
                week.map((day) =>
                  h.td
                    .key(day.label)
                    .attr(
                      "class",
                      cn(
                        "px-2 py-2 text-center font-mono",
                        line.label === "You" && day.load === "heavy" && "font-semibold",
                        line.label === "±" && "text-muted-foreground",
                      ),
                    )
                    .children(line.pick(day)),
                ),
              ),
          ),
          h.tr.key("load").class("border-t border-border").children(
            h.th.attrs({ scope: "row", class: "px-4 py-2 text-left" }).children(Label(h).children("Load")),
            week.map((day) =>
              h.td
                .key(day.label)
                .class("px-2 py-2 text-center")
                .children(
                  day.load &&
                    Badge(h, { variant: day.load === "heavy" ? "warn" : "info", appearance: "label" }).children(day.load),
                ),
            ),
          ),
        ),
      ),
    ),
  );
}

/** "+2", "−1", "0": a lead in starts, either way. */
const signed = (n: number) => (n > 0 ? `+${n}` : n < 0 ? `−${-n}` : "0");
