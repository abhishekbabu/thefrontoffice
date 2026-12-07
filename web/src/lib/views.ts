/**
 * The pages of a league: what each is called, which a competition offers, and
 * the one it opens on. The URL writes a page by the same id (`lib/route.ts`),
 * and the navigation groups them into five sections (`lib/nav/sections.ts`).
 */

/**
 * Every page a league has, in the navigation's order: the five sections'
 * own, the League page's tabs, and Compare, which the navigation does not
 * list — it opens from a player, a to-do item or Players — and the schedule
 * grid, Players' third mode.
 */
export const VIEWS = [
  "today",
  "roster",
  "players",
  "trades",
  "standings",
  "schedule",
  "activity",
  "fixtures",
  "compare",
  "grid",
] as const;

/**
 * One vocabulary rather than two: the id in the code is the word in the URL
 * and the label on screen, so there is no table mapping "scout" to "today"
 * for somebody to get wrong. The words an older version wrote are `RENAMED`.
 */
export type View = (typeof VIEWS)[number];

/** What each page is called: on its tab, and where the assistant says what it can see. */
export const VIEW_LABELS: Record<View, string> = {
  today: "Today",
  roster: "Roster",
  players: "Players",
  trades: "Trades",
  standings: "Standings",
  schedule: "Schedule",
  activity: "Activity",
  fixtures: "Fixtures",
  compare: "Compare",
  grid: "Schedule grid",
};

/**
 * The words an older version wrote in its addresses, and the page each is now,
 * so a bookmark or a link kept from then still opens it. `league` was the table
 * alone, before it became the section the table is one tab of.
 */
export const RENAMED: ReadonlyMap<string, View> = new Map([
  ["matchup", "today"],
  ["rosters", "roster"],
  ["free-agents", "players"],
  ["league", "standings"],
] as const);

/**
 * Whether a competition offers a page at all: only one that finds trades has a
 * Trades page, and only one whose lineups are set a day at a time a schedule
 * grid. The rest every competition has, if only to say it is empty.
 */
export function offers(competition: { finds_trades: boolean; browses_days: boolean }, view: View): boolean {
  if (view === "trades") return competition.finds_trades;

  return view !== "grid" || competition.browses_days;
}

/** What a competition opens on, and what an unrecognized page falls back to. */
export const DEFAULT_VIEW: View = "today";
