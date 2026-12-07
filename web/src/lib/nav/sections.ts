/**
 * The navigation: five sections, in the rail and the phone's bottom bar, each
 * one page or, for League, a page per tab.
 */
import { DEFAULT_VIEW, offers, type View } from "@/lib/views";

/**
 * The five places the navigation offers, in its order: this week's decisions,
 * your roster, the players you could get (from the wire, or weighed side by
 * side), the trades that change the roster, and the league around you, which
 * is reference.
 */
export const SECTIONS = ["today", "roster", "players", "trades", "league"] as const;

export type Section = (typeof SECTIONS)[number];

/** What each section is called, and the page it opens on. */
export const SECTION: Record<Section, { label: string; opens: View }> = {
  today: { label: "Today", opens: "today" },
  roster: { label: "Roster", opens: "roster" },
  players: { label: "Players", opens: "players" },
  trades: { label: "Trades", opens: "trades" },
  league: { label: "League", opens: "standings" },
};

/**
 * The League page's tabs, in their order: the table, then the season ahead and the season played, the moves made, the real games, and how
 * good the app's calls have been.
 */
export const LEAGUE_TABS = ["standings", "schedule", "season", "activity", "fixtures", "accuracy"] as const satisfies readonly View[];

/**
 * The page to open in another league, from `view` in this one: the same page
 * (Compare is Players, its comparison being this league's; the schedule grid
 * too, where that league draws none), or Today where that league
 * does not offer it — Trades, where nothing finds trades.
 */
export function carried(
  view: View,
  competition: Parameters<typeof offers>[0],
): View {
  const mode = view === "grid" || view === "planner" || view === "trends";
  const page = view === "compare" || (mode && !offers(competition, view)) ? SECTION.players.opens : view;

  return offers(competition, page) ? page : DEFAULT_VIEW;
}

/** The section a page is under, which the navigation marks while the page is on screen. */
export const SECTION_OF: Record<View, Section> = {
  today: "today",
  roster: "roster",
  players: "players",
  trades: "trades",
  standings: "league",
  schedule: "league",
  season: "league",
  activity: "league",
  fixtures: "league",
  accuracy: "league",
  compare: "players",
  grid: "players",
  planner: "players",
  trends: "players",
};
