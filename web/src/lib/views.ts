/**
 * The pages of a league: what each is called, which a competition offers, and
 * the one it opens on. The URL writes a page by the same id (`lib/route.ts`),
 * and the navigation groups them into five sections (`lib/nav/sections.ts`).
 */

/**
 * Every page a league has, in the navigation's order: the five sections'
 * own, the League page's tabs, and Compare, which the navigation does not
 * list — it opens from a player, a to-do item or Players — and the schedule
 * grid, the Planner and usage trends, Players' other modes.
 */
export const VIEWS = [
  "today",
  "roster",
  "players",
  "trades",
  "standings",
  "schedule",
  "season",
  "activity",
  "fixtures",
  "accuracy",
  "compare",
  "grid",
  "planner",
  "trends",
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
  season: "Season",
  activity: "Activity",
  fixtures: "Fixtures",
  accuracy: "Accuracy",
  compare: "Compare",
  grid: "Schedule grid",
  planner: "Planner",
  trends: "Trends",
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
 * Trades page, only one that draws a schedule grid one, only one whose moves can be planned over
 * periods a Planner, only one reading something the accuracy page grades (`grades_calls`: forecast weeks,
 * projections kept, trades made) that page, only one that reads its
 * players' shares of the game usage trends, and only one whose season played can be read for luck a
 * Season tab. The rest every competition has, if only to say it is empty.
 */
export function offers(
  competition: {
    finds_trades: boolean;
    draws_grid: boolean;
    plans_moves?: boolean | undefined;
    grades_calls?: boolean | undefined;
    reads_trends?: boolean | undefined;
    reads_luck?: boolean | undefined;
    reads_race?: boolean | undefined;
  },
  view: View,
): boolean {
  if (view === "trades") return competition.finds_trades;

  if (view === "planner") return competition.plans_moves ?? false;

  if (view === "accuracy") return competition.grades_calls ?? false;

  if (view === "trends") return competition.reads_trends ?? false;

  if (view === "season") return (competition.reads_luck ?? false) || (competition.reads_race ?? false);

  return view !== "grid" || competition.draws_grid;
}

/** What a competition opens on, and what an unrecognized page falls back to. */
export const DEFAULT_VIEW: View = "today";
