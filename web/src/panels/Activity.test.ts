import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect, Option } from "effect";
import { HttpResponse } from "msw";
import { AppRoute } from "@/lib/route";
import type { LoggedMove } from "@/lib/queries/moves";
import type { LeagueSchedule, PlayerDetail } from "@/lib/types";
import { ActivityPanel } from "@/panels/Activity";
import { competitionOf, leagueOf } from "@/test/leagues";
import { page } from "@/test/play";
import { playerDetail } from "@/test/players";
import { http, server } from "@/test/server";

const competition = competitionOf({ key: "nfl-sleeper", finds_trades: true });
const league = { ...leagueOf("L1"), name: "Sunday Money" };
const AT = "/nfl-sleeper/L1/activity";

const schedule: LeagueSchedule = {
  headline: [],
  season: [],
  standings: [],
  matches: [],
  activity: [
    {
      when: "16 Nov",
      who: "Rival ↔ Me",
      what: "Trade",
      detail: "+Star QB, $5 FAAB · +Bad RB",
      is_mine: false,
      is_opponent: false,
      bid: "",
      bid_value: null,
      at: null,
      moves: [
        { player_id: "qb1", player: "Star QB", position: "QB", team: "BUF", change: "added", manager: "Rival", team_id: "" },
        { player_id: "", player: "$5 FAAB", position: "", team: "", change: "added", manager: "Rival", team_id: "" },
        { player_id: "rb2", player: "Bad RB", position: "RB", team: "MIA", change: "added", manager: "Me", team_id: "" },
        { player_id: "rb2", player: "Bad RB", position: "RB", team: "MIA", change: "dropped", manager: "Rival", team_id: "" },
        { player_id: "qb1", player: "Star QB", position: "QB", team: "BUF", change: "dropped", manager: "Me", team_id: "" },
      ],
    },
  ],
};

const STAR_QB: PlayerDetail = playerDetail({ player_id: "qb1", name: "Star QB", position: "QB", team: "BUF" });

const trade = HtmlLocator.role("dialog", { name: "Trade by Rival ↔ Me" });
const star = HtmlLocator.role("dialog", { name: "Star QB" });

describe("League activity", () => {
  it.layer(page(AT), { buildPerTest: true })("a move", (it) => {
    it.effect("opens a trade in full, by who got whom", () =>
      Effect.gen(function* () {
        server.use(
          http.get("*/season", () => HttpResponse.json(schedule)),
          http.get("*/moves/made", () => HttpResponse.json([])),
          http.get("*/players/:id", () => HttpResponse.json(STAR_QB)),
          http.get("*/roster", () => HttpResponse.json([])),
          // His drawer reads the moves planned for him.
          http.get("*/leagues/:league/moves/planned", () => HttpResponse.json({ moves: [], move: "waiver" })),
          // And the to-do list, for a move bringing him in.
          http.get("*/week", () => HttpResponse.json({ actions: [] })),
          http.get("*/untouchables", () => HttpResponse.json({ player_ids: [] })),
        );

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(ActivityPanel, { competition, league, route });

        yield* play.click(HtmlLocator.role("button", { name: /Star QB/ }));

        yield* play.expect(trade).toExist();

        const text = play.root.all(trade).map(Locator.textOf).join("");

        assert.match(text, /To Rival.*Star QB.*\$5 FAAB/);

        assert.include(text, "To Me");

        assert.include(text, "QB · BUF");

        // A player opened from the move takes its place, with the way back to it.
        yield* play.click(Locator.inside(trade, HtmlLocator.role("button", { name: /Star QB/ })));

        yield* play.expect(star).toExist();

        yield* play.expect(trade).toBeAbsent();

        yield* play.click(Locator.inside(star, HtmlLocator.role("button", { name: "Trade · Rival ↔ Me" })));

        yield* play.expect(trade).toExist();
      }),
    );
  });
});

const drop = (who: string, player: string, flags: { is_mine?: boolean; is_opponent?: boolean } = {}) => ({
  when: "15 Nov",
  who,
  what: "Add/drop",
  detail: `-${player}`,
  is_mine: flags.is_mine ?? false,
  is_opponent: flags.is_opponent ?? false,
  bid: "",
  bid_value: null,
  at: null,
  moves: [{ player_id: player, player, position: "WR", team: "KC", change: "dropped" as const, manager: who, team_id: "" }],
});

const week = { label: "Week 11", week: 11, win: null, date: "", detail: "", result: "", outcome: null, marks: [], playoffs: false };

const busy: LeagueSchedule = {
  ...schedule,
  season: [{ categories: {}, ...week, opponent: "Lizzo", is_current: true }],
  activity: [...schedule.activity, drop("Lizzo", "Their WR", { is_opponent: true }), drop("Me", "My WR", { is_mine: true }), drop("Other", "Other WR")],
};

const ROWS = HtmlLocator.role("button", { name: /WR|Star QB/ });

describe("Filtering the league's moves", () => {
  it.layer(page(AT), { buildPerTest: true })("by whose they are", (it) => {
    it.effect("narrows to this week's opponent, your own, or the trades", () =>
      Effect.gen(function* () {
        server.use(
          http.get("*/season", () => HttpResponse.json(busy)),
          http.get("*/moves/made", () => HttpResponse.json([])),
        );

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(ActivityPanel, { competition, league, route });

        yield* play.expect(HtmlLocator.role("button", { name: /Their WR/ })).toExist();

        assert.lengthOf(play.root.all(ROWS).map(Locator.textOf), 4);

        yield* play.click(HtmlLocator.role("button", { name: "Opponent · Lizzo" }));

        assert.deepEqual(
          play.root.all(ROWS).map(Locator.textOf).map((t) => t.includes("Their WR")),
          [true],
        );

        yield* play.click(HtmlLocator.role("button", { name: "Mine" }));

        assert.isTrue(play.root.all(ROWS).map(Locator.textOf).every((t) => t.includes("My WR")));

        yield* play.click(HtmlLocator.role("button", { name: "Trades" }));

        assert.isTrue(play.root.all(ROWS).map(Locator.textOf).every((t) => t.includes("Star QB")));
      }),
    );
  });

  it.layer(page(AT), { buildPerTest: true })("in a league with nothing to filter by", (it) => {
    it.effect("offers no filters", () =>
      Effect.gen(function* () {
        server.use(
          http.get("*/season", () => HttpResponse.json({ ...schedule, activity: [drop("Other", "Other WR")] })),
          http.get("*/moves/made", () => HttpResponse.json([])),
        );

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(ActivityPanel, { competition, league, route });

        yield* play.expect(HtmlLocator.role("button", { name: /Other WR/ })).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: "All" })).toBeAbsent();
      }),
    );
  });
});

const MADE: LoggedMove = {
  key: "swap:rb2:rb1",
  kind: "lineup",
  title: "Start Bad RB over Good RB",
  reason: "Good RB is ruled out.",
  verdict: { task: "T1", decision: "AGREE", reason: "Clear upgrade." },
  win_change: null,
      pickup: null,
      swings: [],
  into: [{ player_id: "rb2", name: "Bad RB" }],
  out: [{ player_id: "rb1", name: "Good RB" }],
  suggested_at: "2026-11-15T12:00:00Z",
  made_at: "2026-11-16T12:00:00Z",
  week: 11,
  outcome: [{ label: "In · Bad RB", value: "21.4 pts in 2 games", tone: "neutral", url: "", better: null, hint: "" }],
};

describe("Your moves", () => {
  it.layer(page(AT), { buildPerTest: true })("made from the app's suggestions", (it) => {
    it.effect("say why each was suggested then, and how it has gone since", () =>
      Effect.gen(function* () {
        server.use(
          http.get("*/season", () => HttpResponse.json(schedule)),
          http.get("*/moves/made", () => HttpResponse.json([MADE])),
        );

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(ActivityPanel, { competition, league, route });

        yield* play.expect(Locator.tag("li")).toExist();

        const text = play.root.text();

        assert.isTrue(["Good RB is ruled out.", "Clear upgrade.", "21.4 pts in 2 games"].every((said) => text.includes(said)));
      }),
    );
  });
});
