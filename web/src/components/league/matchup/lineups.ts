import type { Html } from "@effect/ui/html";
import { LineupCard, SideCard, rowsOf } from "@/components/league/lineup";
import { Tabs } from "@/components/ui/controls/tabs";
import { StatCells } from "@/components/ui/stat";
import type { Summary } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Which side of a matchup a page too narrow for both shows. */
export type MatchupSide = "mine" | "theirs";

/** Both sides of the matchup, or your lineup alone where there is nobody across; with the day's own score where it is a day's. */
export function Lineups<M>(
  h: Html.H<M>,
  {
    lineups,
    days,
    onOpen,
    untouchable,
    side,
    onPick,
  }: {
    lineups: Summary;
    days: boolean;
    onOpen: (id: string) => M;
    untouchable: (id: string) => boolean;
    side: MatchupSide;
    /** The caller's message for a side picked by tab. */
    onPick: (side: MatchupSide) => M;
  },
) {
  const { mine, opponent } = lineups;

  return [
    // The day's own score and starts, under the week's in the header.
    days && lineups.headline.length > 0 && StatCells(h, { stats: lineups.headline, class: "rounded-lg border border-border" }),
    opponent
      ? // Side by side once their column fits two (about 470px each, what an
        // NBA row's per-game line needs); before that one at a time, picked by
        // tab, rather than the opponent four screens down. Both sides draw the
        // same columns and row heights, read from either, so slot N sits beside slot N.
        h.div.class("flex flex-col gap-2").children(
          Tabs(h, {
            group: "matchup-side",
            tabs: [
              { id: "mine" as const, label: "You" },
              { id: "theirs" as const, label: "Them" },
            ],
            current: side,
            onPick,
            class: "@min-[60rem]:hidden",
          }),
          h.div.class("grid grid-cols-1 gap-4 @min-[60rem]:grid-cols-2").children(
            h.div
              .attr("class", cn("min-w-0", side !== "mine" && "@max-[60rem]:hidden"))
              .children(SideCard(h, { side: mine, label: "You", onOpen, untouchable, rows: rowsOf(mine, opponent) })),
            h.div
              .attr("class", cn("min-w-0", side !== "theirs" && "@max-[60rem]:hidden"))
              .children(SideCard(h, { side: opponent, label: "Opponent", onOpen, rows: rowsOf(mine, opponent) })),
          ),
        )
      : LineupCard(h, {
          title: "Your lineup",
          lineup: mine?.lineup ?? [],
          bench: mine?.bench ?? [],
          reserve: mine?.reserve ?? [],
          openSpots: mine?.open_spots ?? 0,
          onOpen,
          untouchable,
        }),
  ];
}
