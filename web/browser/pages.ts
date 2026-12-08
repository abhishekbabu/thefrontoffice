/**
 * Every page of the league with something on it: the answers the phone suite
 * needs to reach each page's controls, not just its empty state. Each is the
 * route's own response type, so a model changed on the server fails to compile here.
 */
import type { paths } from "@/lib/schema";
import type { Action, PlayerCard, PlayerDetail } from "@/lib/types";
import { actionOf } from "@/test/actions";
import { playerDetail, REED_WHITE, role } from "@/test/players";

/** What a GET of `path` answers. */
type Answer<P extends keyof paths> = paths[P] extends { get: { responses: { 200: { content: { "application/json": infer T } } } } }
  ? T
  : never;

const AT = "/api/competitions/{key}/leagues/{league_id}";

/** A row of a player table, in the columns the free agents and rosters show. */
const card = (player_id: string, name: string): PlayerCard => ({
  player_id,
  club: "",
  helps: [],
  standing: {},
  this_week: null,
  columns: { Player: name, Pos: "WR", Team: "BUF", Proj: "12.4" },
  values: { Proj: 12.4 },
  ruled_out: false,
  lineup: null,
  folded: [],
  folded_over: "",
  expected_return: null,
  dependence: null,
  dependences: [],
  pickup: null,
  claim: null,
  market: null,
  as_of: null,
  range: null,
  notes: {},
  tones: {},
  roles: { Player: "player" },
});

/** A to-do item with everything a row can offer: a player, a drop, a claim and a win-chance change. */
export const TODO: Action = actionOf({
  key: "add-wr9",
  title: "Pick up Wide Nine",
  player_id: "wr9",
  drop: "Bad RB",
  pickup: "streamer",
  win_change: 0.04,
  when: "Before Sunday",
});

const PLAYERS: PlayerCard[] = [card("wr9", "Wide Nine"), card("wr8", "Wide Eight")];

/** Nine categories, folded behind the Stats toggle as a category league's are. */
const CATEGORIES = ["FG%", "FT%", "3PTM", "PTS", "REB", "AST", "ST", "BLK", "TO"];

/**
 * A roster as wide as a real one reads: a category league's columns, long
 * names, a status with a return and a role, a strong call — what has to fit a
 * laptop's width beside the rail.
 */
const rostered = (player_id: string, name: string, more: Partial<PlayerCard> = {}): PlayerCard => ({
  ...card(player_id, name),
  columns: {
    Player: name,
    Pos: "PG,SG,SF",
    Team: "OKC",
    Slot: "Util",
    ...Object.fromEntries(CATEGORIES.map((c) => [c, "12.3"])),
    Value: "18.3 ↑",
    Lately: "16.5 ↑",
    "G left": "3",
    Status: "GTD",
    Playoffs: "11 g",
    Trade: "Sell high",
  },
  values: { Value: 18.3, Lately: 16.5, "G left": 3 },
  folded: CATEGORIES,
  folded_over: "Last 30 days, a game",
  lineup: "starter",
  expected_return: { day: "2027-01-02", firm: true, source: "ESPN", status: "Out", word: "", as_of: null, url: "" },
  dependence: role("boosted", {
    teammates: [{ ...role("boosted").teammates[0]!, name: "Giannis Antetokounmpo" }, { ...role("boosted").teammates[0]!, name: "Shai Gilgeous-Alexander" }],
  }),
  market: {
    call: "sell_high",
    recent: 16.5,
    season: 11.2,
    prior: 10.9,
    inflated: true,
    measure: "value",
    trend: "up",
    strong: true,
    trading: true,
    label: "Sell high",
    reasons: "16.5 value lately · 11.2 season",
  },
  roles: { Player: "player", Status: "status", Slot: "slot", Trade: "market" },
  notes: { Playoffs: "11 games · usual 11 · W21 3 games · W22 4 games · W23 4 games", Lately: "16.5 value lately · 11.2 season", Trade: "16.5 value lately · 11.2 season" },
  ...more,
});

const ROSTER: PlayerCard[] = [
  rostered("wr9", "Wide Nine"),
  rostered("wr8", "Wide Eight"),
  rostered("sga", "Shai Gilgeous-Alexander"),
  rostered("jjj", "Jaren Jackson Jr.", { lineup: "reserve", ruled_out: true }),
];

/** The wire's rows, marked as a to-do add is: streamer or keeper, and when a claim on one clears. */
const WIRE: PlayerCard[] = [
  {
    ...card("wr9", "Wide Nine"),
    pickup: "keeper",
    claim: { player_id: "wr9", clears: "2026-12-09", missed: 1, plays_before: true, label: "Clears Wed 9 Dec · misses 1 game", tone: "warning" },
  },
  { ...card("wr8", "Wide Eight"), pickup: "streamer" },
];

/** A free agent: nobody holds him, so his drawer offers the watchlist's star. */
export const FREE_AGENT: PlayerDetail = playerDetail({ player_id: "wr9", name: "Wide Nine", position: "WR", team: "BUF", available: true });

const TEAMS: Answer<`${typeof AT}/teams`> = [
  { team_id: "1", name: "The Extraordinarily Long Team Name FC", detail: "8-4", url: "", is_mine: true },
  { team_id: "2", name: "Rival", detail: "8-4", url: "", is_mine: false },
];

export const FREE_AGENTS: Answer<`${typeof AT}/free-agents`> = {
  punted: [],
  players: WIRE,
  picks: [],
  total: 2,
  offset: 0,
  limit: 50,
  positions: ["QB", "RB", "WR", "TE"],
  views: [],
  hints: {},
  budget: [],
  watchable: true,
};

const TRADES: Answer<`${typeof AT}/trades`> = {
  punted: [],
  ideas: [
    {
      team_id: "2",
      team: "Rival",
      giving: ["Bad RB"],
      receiving: ["Star QB"],
      giving_ids: ["rb2"],
      receiving_ids: ["qb1"],
      playoffs: 0.71,
      playoffs_change: 0.09,
      their_playoffs_change: 0.02,
      points: 4.2,
      their_points: 1.1,
      playoff_points: null,
      total: 5.3,
      their_playoffs: 0.55,
      acceptance: null,
      pickup: "",
      form: [],
    },
  ],
  measure: "points",
  window: { open: true, closed_because: null, deadline: null },
  ranked_by: "playoffs_change",
  pickup: "",
};

const match = (label: string, home: string, away: string): Answer<`${typeof AT}/weeks/{week}/games`>["games"][number] => ({
  label,
  home,
  away,
  detail: "Sun 1:00 PM",
  tone: "neutral",
  home_score: null,
  away_score: null,
  kickoff: null,
  yours: [{ player_id: "qb1", name: "Star QB", detail: "QB" }],
  theirs: [],
});

const standing = (rank: number, name: string, team_id: string, is_mine: boolean) => ({
  rank,
  name,
  team_id,
  is_mine,
  detail: "",
  record: "8-4",
  points: "1,312.6",
  points_against: "1,201.4",
  playoffs: "71%",
  waiver_budget: "$64",
  waiver_order: "3",
});

/** A season with a schedule, a table and the activity the drawer test opens. */
export const SEASON_ROWS: Pick<Answer<`${typeof AT}/season`>, "season" | "standings" | "matches"> = {
  season: [
    {
      categories: {},
      label: "Week 12",
      week: 12,
      win: null,
      date: "Nov 23",
      opponent: "Rival",
      detail: "",
      result: "118.2-101.0",
      outcome: "won",
      is_current: false,
      marks: [],
      playoffs: false,
    },
    {
      categories: {},
      label: "Week 13",
      week: 13,
      win: 0.55,
      date: "Nov 30",
      opponent: "Rival",
      detail: "",
      result: "",
      outcome: null,
      is_current: true,
      marks: [],
      playoffs: false,
    },
  ],
  standings: [standing(1, "The Extraordinarily Long Team Name FC", "1", true), standing(2, "Rival", "2", false)],
  matches: [match("Week 13", "The Extraordinarily Long Team Name FC", "Rival")],
};

/** The rest of the league's routes, by path. */
export const PAGE_ANSWERS = {
  "/api/inbox": {
    items: [{ key: "nfl-sleeper", league_id: "L1", league: "Sunday Money", action: TODO }],
    leagues: [
      {
        key: "nfl-sleeper",
        league_id: "L1",
        league: "Sunday Money",
        record: "7-5",
        win: 0.62,
        detail: "",
        url: "",
        public: false,
        pinned: false,
        window: "Week 13",
        opponent: "Rival",
        budget: [],
        // Long names and a gain over a span: the widest a stream's one line reads.
        stream: actionOf({
          key: "add-long",
          title: "Pick up Kentavious Caldwell-Pope, drop Shai Gilgeous-Alexander",
          player_id: "wr8",
          drop: "Bad RB",
          pickup: "keeper",
          gain: { value: 14.59, unit: "fpts", over: "a game" },
        }),
      },
    ],
    failures: [],
  },
  "/api/competitions/nfl-sleeper/leagues/L1/roster": ROSTER,
  "/api/competitions/nfl-sleeper/leagues/L1/teams": TEAMS,
  "/api/competitions/nfl-sleeper/leagues/L1/teams/2/roster": PLAYERS,
  "/api/competitions/nfl-sleeper/leagues/L1/plans": { moves: [], move: "waiver" },
  "/api/competitions/nfl-sleeper/leagues/L1/free-agents": FREE_AGENTS,
  "/api/competitions/nfl-sleeper/leagues/L1/watchlist": { player_ids: [] },
  "/api/competitions/nfl-sleeper/leagues/L1/players/wr9": FREE_AGENT,
  "/api/competitions/nfl-sleeper/leagues/L1/trades": TRADES,
  "/api/competitions/nfl-sleeper/leagues/L1/trades/window": TRADES.window,
  "/api/competitions/nfl-sleeper/leagues/L1/weeks/13/games": { games: [match("Sun", "BUF", "MIA")], byes: ["KC"], note: "" },
  "/api/competitions/nfl-sleeper/leagues/L1/compare": REED_WHITE,
  // The daily league's pages, as wide as a category league's: what the page sweep opens.
  "/api/competitions/nba-yahoo/leagues/D1/roster": ROSTER,
  "/api/competitions/nba-yahoo/leagues/D1/teams": TEAMS,
  "/api/competitions/nba-yahoo/leagues/D1/plans": { moves: [], move: "waiver" },
  // Every position, view and need a category wire offers: the most a phone's header and filters must hold.
  "/api/competitions/nba-yahoo/leagues/D1/free-agents": { ...FREE_AGENTS, positions: ["PG", "SG", "SF", "PF", "C", "G", "F"], views: ["Trending", "IR"] },
  "/api/competitions/nba-yahoo/leagues/D1/teams/needs": [
    { team_id: "1", team: "GM 3", is_mine: true, format: "categories", weak: ["AST", "FG%", "REB"], spare: ["TO"], fewer_wins: [], crunch: [] },
  ],
  "/api/competitions/nba-yahoo/leagues/D1/watchlist": { player_ids: [] },
  "/api/competitions/nba-yahoo/leagues/D1/weeks/7/games": { games: [match("Mon", "BOS", "MIA")], byes: [], note: "" },
};
