/**
 * The daily league's optional pages — Accuracy, Planner, Trends and Season —
 * answered with stress content: a dozen managers with long team names, long
 * player names, many rows. What the page sweep (`sweep.browser.test.ts`)
 * holds each to, as a real league's worst week would draw it.
 */
import type { paths } from "@/lib/schema";
import type { MovePlan } from "@/lib/queries/planner";
import { moveOf, stepOf } from "@/test/plans";
import { race, raceTeam, scenario } from "@/test/race";
import { absence, bench, injuries, luck, team } from "@/test/season";
import { share, trendOf } from "@/test/trends";
import { role } from "@/test/players";

/** What a GET of `path` answers. */
type Answer<P extends keyof paths> = paths[P] extends { get: { responses: { 200: { content: { "application/json": infer T } } } } }
  ? T
  : never;

const AT = "/api/competitions/nba-yahoo/leagues/D1";

type Route = "/api/competitions/{key}/leagues/{league_id}";

const LONG_NAMES = [
  "Shai Gilgeous-Alexander",
  "Giannis Antetokounmpo",
  "Jaren Jackson Jr.",
  "Karl-Anthony Towns",
  "Nickeil Alexander-Walker",
  "Kentavious Caldwell-Pope",
  "Jabari Smith Jr.",
  "Bogdan Bogdanović",
  "Domantas Sabonis",
  "Alperen Şengün",
  "Trey Murphy III",
  "Jonas Valančiūnas",
];

const TEAM_NAMES = [
  "The Extraordinarily Long Team Name FC",
  "Lizzo's Flute Sinfonietta of Greater Atlanta",
  "Wemby's Wingspan Appreciation Society",
  "Process Trusters Anonymous",
  "Rim Protection Racket",
  "Bench Mob Deluxe Edition",
  "Free Throw Line Loiterers",
  "Two-Way Contract Kings",
  "Zone Defense Zealots",
  "Pick and Roll Pantheon",
  "Corner Three Collective",
  "GM 3",
];

const CATEGORIES = ["FG%", "FT%", "3PTM", "PTS", "REB", "AST", "ST", "BLK", "TO"];

const WEEKS = Array.from({ length: 14 }, (_, i) => i + 1);

/** Each team's place in the last week of the race for six: two in, four live (yours among them), the rest out or open. */
const STATUSES = ["clinched", "clinched", "live", "live", "open", "open", "live", "eliminated", "eliminated", "eliminated", "eliminated", "live"] as const;

const LINES = { clinched: "Can't miss", eliminated: "Can't make it", open: "Open" } as const;

/** The last week of a twelve-team race, the live lines long enough to be cut. */
const RACE: Answer<`${Route}/race`> = race({
  final: true,
  teams: TEAM_NAMES.map((name, i) => {
    const status = STATUSES[i]!;
    const rival = TEAM_NAMES[(i + 1) % 12]!;
    const said = `Clinches with a win, or a loss and ${rival} losing`;

    return raceTeam({
      team_id: `t.${i + 1}`,
      name,
      mine: name === "GM 3",
      record: `${11 - Math.floor(i / 2)}-${2 + Math.floor(i / 2)}`,
      status,
      live: status === "live",
      line: status === "live" ? said : LINES[status],
      playoffs: Math.max(0, 1 - i * 0.09),
      scenarios: status === "live" ? [scenario({ said: `${said} · ${rival} on points` })] : [],
    });
  }),
});

/** A season of fourteen weeks in a twelve-team league, every manager's luck, ten benched starts and their cost. */
const LUCK: Answer<`${Route}/luck`> = luck({
  weeks: 14,
  through: 14,
  teams: TEAM_NAMES.map((name, i) =>
    team({
      team_id: `t.${i + 1}`,
      name,
      mine: name === "GM 3",
      record: { wins: 14 - i, losses: i, ties: 0 },
      all_play: { wins: 120 - i * 7, losses: 34 + i * 7, ties: 0 },
      expected_wins: 11 - i * 0.6,
      luck: Number((1.8 - i * 0.3).toFixed(1)),
    }),
  ),
  benched: LONG_NAMES.slice(0, 10).map((name, i) => bench(14 - i, name, 3 - (i % 3), 1 + (i % 2), i % 2 ? `2026-11-${String(10 + i).padStart(2, "0")}` : null)),
  costs: WEEKS.slice(0, 6).map((week) => ({ week, was: "loss", could: week % 2 ? "win" : "tie", categories: CATEGORIES.slice(week % 4, (week % 4) + 3), inferred: week % 3 === 0 })),
  injuries: injuries({
    weeks: 14,
    lost: 2.36,
    flipped: WEEKS.slice(0, 5).map((week) => ({ week, was: "loss", could: "win", categories: CATEGORIES.slice(week % 4, (week % 4) + 5), inferred: false })),
    absences: LONG_NAMES.slice(0, 8).map((name, i) => absence(name, 40 - i * 4, 38 - i * 4)),
  }),
});

/** The build the roster fits, every punt it might take, and fourteen weeks of every category's result. */
const BUILD: Answer<`${Route}/build`> = {
  categories: CATEGORIES,
  build: { punted: [] },
  fits: CATEGORIES.slice(0, 6).map((category, i) => ({ punted: i ? [category, CATEGORIES[(i + 3) % 9]!] : [category], wins: 6.2 - i * 0.3, kept: 8 - i, rate: 0.69 - i * 0.02 })),
  source: "season",
  changes: [],
};

const PROFILE: Answer<`${Route}/season/profile`> = {
  weeks: WEEKS.map((week) => ({
    week,
    label: `Week ${week}`,
    results: Object.fromEntries(CATEGORIES.map((category, i) => [category, (week + i) % 3 === 0 ? "lost" : (week + i) % 5 === 0 ? "drawn" : "won"])),
  })),
  totals: CATEGORIES.map((name, i) => ({ name, won: 8 - (i % 4), lost: 4 + (i % 3), tied: 2 - (i % 2) })),
};

/** Every forecast graded, its buckets, and twenty-five calls under long titles. */
const ACCURACY: Answer<`${Route}/accuracy`> = {
  since: "2026-10-21T18:00:00Z",
  weeks: {
    matchups: 168,
    brier: 0.19,
    drift: "right",
    buckets: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map((i) => ({
      low: i / 10,
      high: (i + 1) / 10,
      matchups: 12 + i,
      predicted: i / 10 + 0.05,
      won: Math.min(1, i / 10 + 0.05 + (i % 3 ? 0.04 : -0.06)),
      drift: i % 3 ? "low" : "right",
    })),
  },
  categories: null,
  projections: null,
  replayed: null,
  history: [],
  pooled: null,
  pooled_leagues: 0,
  grades: [
    { kind: "streamer", made: 48, graded: 44, hits: 29 },
    { kind: "trade", made: 6, graded: 5, hits: 3 },
    { kind: "market", made: 31, graded: 27, hits: 16 },
  ],
  calls: Array.from({ length: 25 }, (_, i) => ({
    kind: (["streamer", "trade", "market"] as const)[i % 3]!,
    title: `Add ${LONG_NAMES[i % 12]}, drop ${LONG_NAMES[(i + 5) % 12]}`,
    week: 14 - (i % 14),
    at: `2026-12-${String(1 + (i % 6)).padStart(2, "0")}T18:00:00Z`,
    hit: i % 4 === 0 ? false : i % 7 === 0 ? null : true,
    categories: CATEGORIES.slice(i % 6, (i % 6) + 3),
    since: null,
    measure: null,
  })),
};

/** Six periods of moves between long names, the runners-up, and a budget in the league's words. */
const PLAN: MovePlan = {
  span: "W8–13",
  best: {
    gain: 41.3,
    steps: [8, 9, 10, 11, 12, 13].map((period, i) =>
      stepOf({
        period,
        label: `W${period}`,
        moves: i % 2 ? [] : [moveOf(LONG_NAMES[i]!, LONG_NAMES[i + 6]!), ...(i === 4 ? [moveOf(LONG_NAMES[1]!, LONG_NAMES[9]!)] : [])],
        free: 2 - (i % 2),
        expected: 61.4 + i,
        rolled: i % 2 === 1,
      }),
    ),
  },
  now: { gain: 22.4, steps: [stepOf({ period: 8, label: "W8", moves: [moveOf(LONG_NAMES[0]!, LONG_NAMES[6]!)], rolled: false })] },
  alternatives: [1, 2, 3].map((n) => ({ gain: 38 - n * 3, steps: [stepOf({ period: 8 + n, label: `W${8 + n}`, moves: [moveOf(LONG_NAMES[n + 2]!, LONG_NAMES[n + 7]!)], rolled: false })] })),
  budget: [{ kind: "adds", amount: 4, limit: 4, hit: 0, chip: null, chips: [], label: "4 adds left this week", tone: "neutral" }],
  allowance: { kind: "adds", amount: 4, limit: 4, hit: 0, chip: null, chips: [], label: "4 adds left this week", tone: "neutral" },
  unit: "value",
  funds: "",
};

/** Thirty players moving, long names first, with reasons, breakouts and new starters among them. */
const TRENDS: Answer<`${Route}/players/trends`> = {
  recent: "last 5 games",
  season: "season",
  watchable: true,
  wire_rising: 30,
  wire_breakouts: 6,
  trends: Array.from({ length: 30 }, (_, i) =>
    trendOf(`t${i}`, {
      name: LONG_NAMES[i % 12]!,
      team: ["MIA", "OKC", "MEM", "SAC"][i % 4]!,
      position: ["PG,SG", "SF,PF", "C", "SG,SF,PF"][i % 4]!,
      held: (["free", "mine", "rival"] as const)[i % 3]!,
      breakout: i % 5 === 0,
      new_starter: i % 7 === 3,
      reason: i % 4 === 1 ? role("boosted", { teammates: [{ ...role("boosted").teammates[0]!, name: LONG_NAMES[(i + 3) % 12]! }] }) : null,
      measures: [share("Min", 18 + (i % 9), 31 - (i % 6), "up"), share("Usg", 15, 22, "up", true), share("Reb", 4.1, 7.8, "up")],
    }),
  ),
};

/** The optional pages' answers, by path. */
export const OPTIONAL_ANSWERS = {
  [`${AT}/luck`]: LUCK,
  [`${AT}/race`]: RACE,
  [`${AT}/build`]: BUILD,
  [`${AT}/build/buy`]: { buys: [] },
  [`${AT}/season/profile`]: PROFILE,
  [`${AT}/accuracy`]: ACCURACY,
  [`${AT}/planner`]: PLAN,
  [`${AT}/players/trends`]: TRENDS,
};
