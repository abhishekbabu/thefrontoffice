/** The pages the shell shows beside its rail: each loaded on first open, and how wide each runs. */
import { Component } from "@effect/ui";
import type { Html } from "@effect/ui/html";
import { Empty } from "@/components/ui/state";
import type { Competition } from "@/lib/types";
import type { View } from "@/lib/views";

/**
 * Each page loads when it is first opened rather than in the first download:
 * the entry bundle is what every visit waits on, and it was carrying all of them.
 * The shell indexes it by `View`, so a view added without a page fails to compile.
 */
export const PANELS = {
  today: Component.lazy("MatchupPanel", () => import("@/panels/Matchup").then((m) => m.MatchupPanel)),
  roster: Component.lazy("RostersPanel", () => import("@/panels/Rosters").then((m) => m.RostersPanel)),
  players: Component.lazy("FreeAgentsPanel", () => import("@/panels/FreeAgents").then((m) => m.FreeAgentsPanel)),
  trades: Component.lazy("TradesPanel", () => import("@/panels/Trades").then((m) => m.TradesPanel)),
  standings: Component.lazy("LeaguePanel", () => import("@/panels/LeaguePanel").then((m) => m.LeaguePanel)),
  schedule: Component.lazy("SchedulePanel", () => import("@/panels/Schedule").then((m) => m.SchedulePanel)),
  season: Component.lazy("SeasonPanel", () => import("@/panels/Season").then((m) => m.SeasonPanel)),
  activity: Component.lazy("ActivityPanel", () => import("@/panels/Activity").then((m) => m.ActivityPanel)),
  fixtures: Component.lazy("FixturesPanel", () => import("@/panels/Fixtures").then((m) => m.FixturesPanel)),
  accuracy: Component.lazy("AccuracyPanel", () => import("@/panels/Accuracy").then((m) => m.AccuracyPanel)),
  compare: Component.lazy("ComparePanel", () => import("@/panels/Compare").then((m) => m.ComparePanel)),
  grid: Component.lazy("GridPanel", () => import("@/panels/Grid").then((m) => m.GridPanel)),
  planner: Component.lazy("PlannerPanel", () => import("@/panels/Planner").then((m) => m.PlannerPanel)),
  trends: Component.lazy("TrendsPanel", () => import("@/panels/Trends").then((m) => m.TrendsPanel)),
};

/** Only where a model is configured, and then after the page it docks beside. */
export const Assistant = Component.lazy("Assistant", () => import("@/components/league/assistant").then((m) => m.Assistant));

export const SettingsPanel = Component.lazy("SettingsPanel", () => import("@/panels/Settings").then((m) => m.SettingsPanel));
export const Landing = Component.lazy("Landing", () => import("@/panels/Landing").then((m) => m.Landing));

/**
 * How wide each view runs (`--page-max` in index.css), by what its content
 * needs: a list or a few-column table keeps a reading width, so a row's
 * figures stay near its name; Players, fifteen-odd columns that truncate
 * even at full width, take the whole column; the rest run wide, and
 * Today goes two-across once there is room. `Record<View, …>` makes a view
 * added without a width fail to compile.
 */
export const WIDTH: Record<View, "reading" | "full" | "wide"> = {
  today: "full",
  roster: "full",
  players: "wide",
  trades: "full",
  standings: "reading",
  schedule: "reading",
  season: "reading",
  activity: "reading",
  fixtures: "reading",
  accuracy: "reading",
  compare: "reading",
  grid: "full",
  planner: "reading",
  trends: "reading",
};

/** Nothing is configured — say what to set rather than showing an empty shell. */
export function NothingConnected<M>(h: Html.H<M>, competitions: readonly Competition[]) {
  return h.div.class("mx-auto max-w-xl p-5").children(
    Empty(h, {
      title: "Nothing connected yet",
      detail: "Set one of these in Settings, or in .env directly.",
      action: [
        h.ul.class("flex w-full flex-col gap-2").children(
          competitions.map((s) =>
            h.li
              .key(s.key)
              .class("flex items-baseline justify-between gap-4 border-b border-border py-2 text-sm")
              .children(
                h.span(s.label),
                h.code.class("font-mono text-[12px] text-muted-foreground").children(s.requires),
              ),
          ),
        ),
      ],
    }),
  );
}
