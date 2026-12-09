/**
 * The server, as the browser suite answers for it: fixture JSON for the API
 * routes a test opens, an error the app shows for any other, and nothing at
 * all for a request leaving the machine (the web fonts), so a run is hermetic.
 */
import type { Page } from "@playwright/test";
import type { Schema } from "effect";
import { missed } from "./suite";
import { completed } from "@/test/contract";
import type { LeagueSchedule, PlayerDetail, Summary } from "@/lib/types";
import { competitionOf, leagueOf } from "@/test/leagues";
import { playerDetail } from "@/test/players";
import type { ScheduleGrid } from "@/panels/grid/counts";
import { period, rowsOf } from "@/test/slates";
import { offers, VIEWS } from "@/lib/views";
import { OPTIONAL_ANSWERS } from "./optional-pages";
import { PAGE_ANSWERS, SEASON_ROWS, TODO } from "./pages";

export const COMPETITION = competitionOf({ key: "nfl-sleeper", name: "NFL", label: "NFL", sport: "football", finds_trades: true });

export const LEAGUE = { ...leagueOf("L1"), name: "Sunday Money" };

/** A season with one trade in its activity: a drawer that opens a player's drawer. */
const SEASON: LeagueSchedule = {
  headline: [],
  ...SEASON_ROWS,
  activity: [
    {
      when: "16 Nov",
      who: "Rival ↔ Me",
      what: "Trade",
      detail: "+Star QB · +Bad RB",
      is_mine: false,
      is_opponent: false,
      bid: "",
      bid_value: null,
      at: null,
      moves: [
        { player_id: "qb1", player: "Star QB", position: "QB", team: "BUF", change: "added", manager: "Rival", team_id: "" },
        { player_id: "rb2", player: "Bad RB", position: "RB", team: "MIA", change: "added", manager: "Me", team_id: "" },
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
  range: null,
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
  actions: [TODO],
  fixtures: [],
  boosts: null,
  window: "Week 13 · Nov 27-Dec 1",
  categories: [],
  contest: null,
  result: null,
  bracket: null,
  weeks: null,
  days: null,
  budget: [],
};

/** A competition setting its lineups day by day, stepped by week and by day, dated by its reads. */
export const DAILY = competitionOf({
  key: "nba-yahoo",
  name: "NBA",
  label: "NBA",
  sport: "basketball",
  browses_weeks: true,
  browses_days: true,
  draws_grid: true,
  dates_reads: true,
  // Every optional page, so the page sweep opens each: Accuracy, Planner, Trends and Season.
  grades_calls: true,
  plans_moves: true,
  reads_trends: true,
  reads_luck: true,
  reads_race: true,
  reads_needs: true,
});

const DAILY_LEAGUE = { ...leagueOf("D1"), name: "GM 3" };

/** A day of week 7 that is not today: both steppers show, each with its way back. */
const DAY: Summary = {
  ...WEEK,
  window: "Week 7 · Nov 30-Dec 13",
  weeks: { week: 7, current: 7, first: 1, last: 20 },
  days: { day: "2026-12-05", first: "2026-11-30", last: "2026-12-13", today: "2026-12-06" },
};

const DAILY_AT = "/api/competitions/nba/platforms/yahoo/leagues/D1";

const CLUBS = ["ATL", "BOS", "CHI", "DAL", "DEN", "LAL", "MIA", "NYK", "PHX", "SAC"];

/** Week 7's fourteen days, 30 Nov to 13 Dec, each titled as the grid titles it: "Mon 30 Nov". */
const FORTNIGHT = Array.from({ length: 14 }, (_, i) => {
  const at = new Date(Date.UTC(2026, 10, 30 + i));
  const [weekday = "", date = "", month = ""] = at.toUTCString().replace(",", "").split(" ");

  return { label: `${weekday} ${Number(date)} ${month}`, day: at.toISOString().slice(0, 10) };
});

/** Games on day `i` of the fortnight: none on the eighth (a break), two every third day (an off-night), else four. */
const gamesOn = (i: number) => (i === 7 ? 0 : i % 3 === 1 ? 2 : 4);

/** A two-week schedule grid: every third day an off-night, one day a break; your lineup open on odd days. */
const GRID: ScheduleGrid = {
  period: "day",
  periods: FORTNIGHT.map(({ label, day }, i) =>
    period(day, label.split(" ").slice(0, 2).join(" "), {
      title: label,
      yours: 8,
      theirs: 7,
      open: gamesOn(i) ? i % 2 : 0,
      fits: gamesOn(i) && i % 2 ? ["C"] : [],
      off: gamesOn(i) === 2,
    }),
  ),
  rows: rowsOf(
    FORTNIGHT.length,
    FORTNIGHT.flatMap((_, i) =>
      Array.from(
        { length: gamesOn(i) },
        (_, n) => [i, CLUBS[(i + 2 * n) % CLUBS.length] ?? "", CLUBS[(i + 2 * n + 1) % CLUBS.length] ?? ""] as const,
      ),
    ),
    {},
    Object.fromEntries(CLUBS.flatMap((club, i) => (i % 4 === 0 ? [[club, [1, 0] as const]] : []))),
  ),
  figures: [
    { label: "Off", hint: "Games in a period fewer clubs play in than usual", lower_is_better: false },
    { label: "B2B", hint: "Games the day after another", lower_is_better: true },
  ],
  positions: ["PG", "SG", "SF", "PF", "C"],
  groups: [{ label: "G", positions: ["PG", "SG"] }],
  numbered: false,
  idle: "",
  note: "",
};

/** Every page the fixtures' two leagues offer, as the navigation offers them: what the page sweep opens. */
export const OFFERED: string[] = [
  { competition: COMPETITION, league: "L1" },
  { competition: DAILY, league: "D1" },
].flatMap(({ competition, league }) => VIEWS.filter((view) => offers(competition, view)).map((view) => `/${competition.key}/${league}/${view}`));

/** A fixture as the server would send it: completed to its endpoint's schema, at its status (`test/contract.ts`). */
function fulfilled(method: string, url: string, answer: Schema.Json) {
  const { body, status } = completed(method, url, answer);

  return { json: body, status };
}

/** Every answer, by the API path it answers. */
const ANSWERS = new Map(
  Object.entries({
  "/api/competitions": [COMPETITION, DAILY],
  "/api/competitions/nba/platforms/yahoo/leagues": [DAILY_LEAGUE],
  [`${DAILY_AT}/week`]: DAY,
  [`${DAILY_AT}/weeks/7/days/default`]: DAY,
  // The week before, which the page reads ahead for the step back.
  [`${DAILY_AT}/weeks/6`]: { ...DAY, weeks: { ...DAY.weeks, week: 6 }, days: null },
  [`${DAILY_AT}/schedule`]: GRID,
  [`${DAILY_AT}/season`]: SEASON,
  [`${DAILY_AT}/moves/made`]: [],
  [`${DAILY_AT}/untouchables`]: { player_ids: [] },
  [`${DAILY_AT}/freshness`]: { session: "live", as_of: null, synced_at: null, stale: 0, stale_reads: [], renews: false, sync_due: false, syncs: false },
  "/api/capabilities": { ai: false, limits: { judged: 10 } },
  "/api/competitions/nfl/platforms/sleeper/leagues": [LEAGUE],
  "/api/competitions/nfl/platforms/sleeper/leagues/L1/season": SEASON,
  "/api/competitions/nfl/platforms/sleeper/leagues/L1/week": WEEK,
  "/api/competitions/nfl/platforms/sleeper/leagues/L1/moves/made": [],
  "/api/competitions/nfl/platforms/sleeper/leagues/L1/players/qb1": STAR_QB,
  "/api/competitions/nfl/platforms/sleeper/leagues/L1/untouchables": { player_ids: [] },
  "/api/settings": [],
  ...PAGE_ANSWERS,
  ...OPTIONAL_ANSWERS,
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

    if (answer !== undefined) return route.fulfill(fulfilled(route.request().method(), route.request().url(), answer));

    missed(page, path);

    return route.fulfill({ status: 404, json: { detail: `No fixture for ${path}.`, code: "not_found", remedy: null } });
  });
}
