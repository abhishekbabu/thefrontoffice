import type { Html } from "@effect/ui/html";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { kickoff } from "@/lib/times";
import type { Match } from "@/lib/types";
import { cn } from "@/lib/utils";

/** How far above the week's usual day a day must be to read as heavy, or below it as light. */
const HEAVY = 1.25;
const LIGHT = 0.75;

/** One day of the week as the grid reads it: how many of your players play on it, and of your opponent's. */
export interface Day {
  label: string;
  yours: number;
  theirs: number;
  load: "heavy" | "light" | "";
}

/** When a game is played, as a day: its kickoff in the viewer's zone where known, the day the schedule gives otherwise. */
export const slot = (game: Match) => (game.kickoff ? kickoff(game.kickoff) : game.label);

/**
 * The week's days in order, each with how many players of yours and of your
 * opponent's have a game on it, a player counted once a day. A day is heavy
 * or light against your own usual day this week, which is what a stream or a
 * benching is weighed against.
 */
export function days(games: readonly Match[]): Day[] {
  const by = new Map<string, { yours: Set<string>; theirs: Set<string> }>();

  for (const game of games) {
    const day = by.get(slot(game)) ?? { yours: new Set<string>(), theirs: new Set<string>() };

    for (const p of game.yours) day.yours.add(p.player_id);

    for (const p of game.theirs) day.theirs.add(p.player_id);

    by.set(slot(game), day);
  }

  const counted = [...by].map(([label, day]) => ({ label, yours: day.yours.size, theirs: day.theirs.size }));
  const usual = counted.reduce((sum, day) => sum + day.yours, 0) / Math.max(counted.length, 1);

  return counted.map((day) => ({
    ...day,
    load: usual > 0 && day.yours >= usual * HEAVY ? "heavy" : usual > 0 && day.yours <= usual * LIGHT ? "light" : "",
  }));
}

/**
 * Your players against your opponent's, day by day: where the week's games
 * fall, so a heavy day reads as a crowded lineup and a light one as a gap to stream into.
 *
 * Each day's lead is said as a signed figure as well as by weight, and a heavy
 * or light day says so in a word, so none of it rests on color.
 */
export function DayGrid<M>(h: Html.H<M>, { games }: { games: readonly Match[] }) {
  const week = days(games);

  return Card(h).children(
    CardHeader(h).children(h.span("Players in action"), h.span(`${week.length} days`)),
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

/** "+2", "−1", "0": a lead in players, either way. */
const signed = (n: number) => (n > 0 ? `+${n}` : n < 0 ? `−${-n}` : "0");
