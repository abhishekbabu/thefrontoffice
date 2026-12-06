/**
 * The server, as the browser suite answers for it: fixture JSON for the API
 * routes a test opens, an error the app shows for any other, and nothing at
 * all for a request leaving the machine (the web fonts), so a run is hermetic.
 */
import type { Page } from "@playwright/test";
import type { LeagueSchedule, PlayerDetail, Summary } from "@/lib/types";
import { competitionOf, leagueOf } from "@/test/leagues";
import { playerDetail } from "@/test/players";

export const COMPETITION = competitionOf({ key: "nfl-sleeper", name: "NFL", label: "NFL", sport: "football", finds_trades: true });

export const LEAGUE = { ...leagueOf("L1"), name: "Sunday Money" };

/** A season with one trade in its activity: a drawer that opens a player's drawer. */
const SEASON: LeagueSchedule = {
  headline: [],
  season: [],
  standings: [],
  matches: [],
  activity: [
    {
      when: "16 Nov",
      who: "Rival ↔ Me",
      what: "Trade",
      detail: "+Star QB · +Bad RB",
      is_mine: false,
      bid: "",
      moves: [
        { player_id: "qb1", player: "Star QB", position: "QB", team: "BUF", change: "added", manager: "Rival" },
        { player_id: "rb2", player: "Bad RB", position: "RB", team: "MIA", change: "added", manager: "Me" },
      ],
    },
  ],
};

const STAR_QB: PlayerDetail = playerDetail({ player_id: "qb1", name: "Star QB", position: "QB", team: "BUF" });

/** A starter in a lineup, under a name long enough to find a row that will not wrap. */
const spot = (slot: string, player: string) => ({
  player_id: player,
  slot,
  player,
  mark: "",
  detail: "BUF · vs MIA",
  value: "18.4",
  tone: "neutral" as const,
  today: "",
  idle: false,
  kickoff: null,
  scoring: null,
  scored: "",
  projection: "18.4",
  games_left: null,
  line: [],
  as_of: null,
});

const side = (name: string) => ({
  name,
  record: "8-4",
  detail: "",
  points: "112.6",
  lineup: [spot("QB", "Christian McCaffrey-Longname Junior"), spot("FLEX", "Amon-Ra St. Brown")],
  bench: [spot("BN", "Jaxon Smith-Njigba")],
  open_spots: 0,
  reserve: [],
  starts_left: null,
});

/** The week being played: the matchup page, with both lineups. */
const WEEK: Summary = {
  headline: [{ label: "Win chance", value: "62%", tone: "good", url: "", better: "higher", hint: "" }],
  mine: side("The Extraordinarily Long Team Name FC"),
  opponent: side("Rival"),
  actions: null,
  fixtures: [],
  boosts: null,
  window: "Week 13 · Nov 27-Dec 1",
  categories: [],
  contest: null,
  weeks: null,
  days: null,
  budget: [],
};

/** Every answer, by the API path it answers. */
const ANSWERS = new Map(
  Object.entries({
  "/api/competitions": [COMPETITION],
  "/api/capabilities": { ai: false, limits: { judged: 10 } },
  "/api/inbox": { items: [], failures: [] },
  "/api/competitions/nfl-sleeper/leagues": [LEAGUE],
  "/api/competitions/nfl-sleeper/leagues/L1/season": SEASON,
  "/api/competitions/nfl-sleeper/leagues/L1/week": WEEK,
  "/api/competitions/nfl-sleeper/leagues/L1/moves": [],
  "/api/competitions/nfl-sleeper/leagues/L1/players/qb1": STAR_QB,
  "/api/competitions/nfl-sleeper/leagues/L1/roster": [],
  "/api/competitions/nfl-sleeper/leagues/L1/untouchables": { player_ids: [] },
  "/api/settings": [],
  }),
);

/** Answer `page`'s requests from the fixtures above. */
export async function serveApi(page: Page): Promise<void> {
  await page.route(
    (url) => url.hostname !== "127.0.0.1",
    (route) => route.abort(),
  );

  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    const answer = ANSWERS.get(path);

    return answer === undefined
      ? route.fulfill({ status: 404, json: { detail: `No fixture for ${path}.`, code: "not_found", remedy: null } })
      : route.fulfill({ json: answer });
  });
}
