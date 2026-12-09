import { Router } from "@effect/ui";
import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { TestHost } from "@effect/ui/testing";
import { assert, describe, expect, it } from "@effect/vitest";
import { Effect } from "effect";
import { HttpResponse } from "msw";
import { AppRoute } from "@/lib/route";
import type { Action, Side, Summary } from "@/lib/types";
import { JudgedAt, MatchupPanel, undated } from "@/panels/Matchup";
import { competitionOf, leagueOf } from "@/test/leagues";
import { page, showing } from "@/test/play";
import { actionOf } from "@/test/actions";
import { http, server } from "@/test/server";
import { trendOf } from "@/test/trends";

const summary = (extra: Partial<Summary>): Summary => ({
  headline: [],
  mine: null,
  opponent: null,
  actions: null,
  budget: [],
  fixtures: [],
  boosts: null,
  window: "Week 6 · 23-29 Nov",
  categories: [],
  weeks: { week: 6, current: 6, first: 1, last: 21 },
  days: null,
  contest: null,
  result: null,
  bracket: null,
  ...extra,
});

describe("judging again on arrival", () => {
  const competition = competitionOf({ key: "nfl-sleeper" });

  /** A model configured, a week with a to-do list, and a kept judgment the server says is due; counts the judgments asked for. */
  function answering({
    due,
    judged = "answers",
    stale = false,
    moves = [],
  }: {
    due: boolean;
    judged?: "answers" | "hangs";
    /** Whether the kept judgment is of another version of the list. */
    stale?: boolean;
    moves?: readonly object[];
  }) {
    const judgments: string[] = [];

    server.use(
      http.get("*/api/capabilities", () => HttpResponse.json({ ai: true })),
      http.get("*/week", () => HttpResponse.json(summary({ actions: [] }))),
      http.get("*/untouchables", () => HttpResponse.json({ player_ids: [] })),
      // Still due after a judgment too: the page must not ask again in a loop.
      http.get("*/judgment", () =>
        HttpResponse.json({ due, stale, answered_at: new Date().toISOString(), answer: { moves } }),
      ),
      http.post("*/judgment", ({ request }) => {
        judgments.push(new URL(request.url).pathname);

        return judged === "hangs" ? new Promise<never>(() => {}) : HttpResponse.json({});
      }),
    );

    return judgments;
  }

  const props = (league: string) =>
    Effect.map(Router.props(AppRoute), ({ route }) => ({ competition, league: leagueOf(league), route }));

  it.layer(page("/nfl/L1"), { buildPerTest: true })("a league whose week has moved on", (it) => {
    it.effect("asks once for a league whose judgment is due, however often the page renders", () =>
      Effect.gen(function* () {
        const judgments = answering({ due: true });
        const play = yield* HtmlPlay.make(MatchupPanel, props("L1"));

        play.root.setProps(yield* props("L1"));

        yield* TestHost.settle;

        assert.deepStrictEqual(judgments, ["/api/competitions/nfl/platforms/sleeper/leagues/L1/judgment"]);

        yield* play.expect(HtmlLocator.role("button", { name: "Judge again" })).toExist();
      }),
    );

    it.effect("asks again for another league", () =>
      Effect.gen(function* () {
        const judgments = answering({ due: true });
        const play = yield* HtmlPlay.make(MatchupPanel, props("L1"));

        play.root.setProps(yield* props("L2"));

        yield* TestHost.settle;

        assert.deepStrictEqual(judgments, [
          "/api/competitions/nfl/platforms/sleeper/leagues/L1/judgment",
          "/api/competitions/nfl/platforms/sleeper/leagues/L2/judgment",
        ]);
      }),
    );

    it.effect("never asks where the judgment is not due", () =>
      Effect.gen(function* () {
        const judgments = answering({ due: false });

        yield* HtmlPlay.make(MatchupPanel, props("L1"));

        assert.deepStrictEqual(judgments, []);
      }),
    );

    it.effect("asks again for a judgment of an older list, saying so and showing none of its suggestions meanwhile", () =>
      Effect.gen(function* () {
        const suggested = {
          action: "ADD",
          player: "Old Suggestion",
          position: "TE",
          team: "NYG",
          metric: "",
          rationale: "",
          replaces: "",
          title: "Pick up Old Suggestion",
        };

        const judgments = answering({ due: true, stale: true, judged: "hangs", moves: [suggested] });

        const play = yield* HtmlPlay.make(MatchupPanel, props("L1"));

        yield* TestHost.settle;

        assert.deepStrictEqual(judgments, ["/api/competitions/nfl/platforms/sleeper/leagues/L1/judgment"]);

        assert.notInclude(play.root.text(), "Old Suggestion");

        assert.include(play.root.text(), "re-judging");

        assert.notInclude(play.root.text(), "judged ");
      }),
    );

    it.effect("never asks while one is already running", () =>
      Effect.gen(function* () {
        const judgments = answering({ due: true, judged: "hangs" });
        const play = yield* HtmlPlay.make(MatchupPanel, props("L1"));

        play.root.setProps(yield* props("L2"));

        yield* TestHost.settle;

        assert.deepStrictEqual(judgments, ["/api/competitions/nfl/platforms/sleeper/leagues/L1/judgment"]);
      }),
    );
  });
});

describe("undated", () => {
  it("drops the week the stepper already shows, however the competition words it", () => {
    expect(undated("Week 11 · 19-23 Nov")).toBe("19-23 Nov");
    expect(undated("Gameweek 10 · in progress")).toBe("in progress");
    expect(undated("GW 2 · deadline Sat")).toBe("deadline Sat");
  });
});

describe("JudgedAt", () => {
  it.layer(page(), { buildPerTest: true })("the list's judgment", (it) => {
    it.effect("says stale once, beside when the list was judged, only while something on it has changed", () =>
      Effect.gen(function* () {
        const at = new Date().toISOString();

        const stale = yield* HtmlPlay.make(showing((h) => JudgedAt(h, { at, stale: true })), {});

        assert.match(stale.root.text(), /^judged .+ · stale$/);

        const fresh = yield* HtmlPlay.make(showing((h) => JudgedAt(h, { at, stale: false })), {});

        assert.notInclude(fresh.root.text(), "stale");
      }),
    );

    it.effect("names a judgment of another list by that list's day, never as this one's", () =>
      Effect.gen(function* () {
        const at = "2026-12-01T18:29:00Z";

        const day = new Date(at).toLocaleDateString(undefined, { weekday: "short" });

        const kept = yield* HtmlPlay.make(showing((h) => JudgedAt(h, { at, stale: false, superseded: true })), {});

        assert.include(kept.root.text(), day);

        assert.notInclude(kept.root.text(), "judged");

        const asking = yield* HtmlPlay.make(
          showing((h) => JudgedAt(h, { at, stale: false, superseded: true, judging: true })),
          {},
        );

        assert.include(asking.root.text(), "re-judging");
      }),
    );
  });
});

describe("a week a day at a time", () => {
  const competition = competitionOf({ key: "nba-yahoo", browses_weeks: true, browses_days: true });
  const league = leagueOf("478.l.1");

  const side = (name: string, player: string): Side => ({
    name,
    record: "",
    detail: "",
    points: "",
    lineup: [
      {
        player_id: player,
        slot: "PG",
        player,
        mark: "",
        detail: "PG · LAL",
        value: "",
        tone: "neutral",
        as_of: null,
        today: "vs BOS",
        idle: false,
        kickoff: null,
        scoring: null,
        scored: "",
        projection: "",
        games_left: null,
        line: [],
        range: null,
      },
    ],
    bench: [],
    reserve: [],
    open_spots: 0,
    starts_left: null,
  });

  it.layer(page("/nba-yahoo/478.l.1"), { buildPerTest: true })("the lineups", (it) => {
    it.effect("shows the day's lineups, and asks for the day stepped to", () =>
      Effect.gen(function* () {
        const asked: string[] = [];

        server.use(
          http.get("*/api/capabilities", () => HttpResponse.json({ ai: false })),
          http.get("*/untouchables", () => HttpResponse.json({ player_ids: [] })),
          http.get("*/week", () =>
            HttpResponse.json(summary({ mine: side("Mine", "Week Row"), opponent: side("Theirs", "Their Week Row") })),
          ),
          // The week just played, read for its one-line result above the week being played.
          http.get("*/weeks/5", () => HttpResponse.json(summary({ window: "Week 5" }))),
          http.get("*/weeks/6/days/:day", ({ params }) => {
            const on = params["day"] === "default" ? "2026-11-24" : String(params["day"]);

            asked.push(on);

            return HttpResponse.json(
              summary({
                mine: side("Mine", `Mine on ${on}`),
                opponent: side("Theirs", `Theirs on ${on}`),
                headline: [{ label: "Starts", value: "2 – 4", tone: "neutral", url: "", better: null, hint: "" }],
                days: { day: on, first: "2026-11-23", last: "2026-11-29", today: "2026-11-24" },
              }),
            );
          }),
        );

        const props = Effect.map(Router.props(AppRoute), ({ route }) => ({ competition, league, route }));
        const play = yield* HtmlPlay.make(MatchupPanel, props);

        const before = play.root.text();

        assert.include(before, "Mine on 2026-11-24");

        assert.notInclude(before, "Week Row");

        assert.include(before, "Starts");

        yield* play.click(HtmlLocator.role("button", { name: "Wed 25 Nov" }));

        // The address now names the day; the shell hands the page its new route.
        play.root.setProps(yield* props);

        yield* TestHost.settle;

        assert.deepStrictEqual(asked, ["2026-11-24", "2026-11-25"]);

        assert.include(play.root.text(), "Theirs on 2026-11-25");
      }),
    );
  });
});

describe("the week just played", () => {
  const competition = competitionOf({ key: "fpl", browses_weeks: true, week_word: "gameweek" });

  it.layer(page("/fpl/L1"), { buildPerTest: true })("under the week being played", (it) => {
    it.effect("is one line of its result, which opens it", () =>
      Effect.gen(function* () {
        server.use(
          http.get("*/api/capabilities", () => HttpResponse.json({ ai: false })),
          http.get("*/untouchables", () => HttpResponse.json({ player_ids: [] })),
          http.get("*/week", () => HttpResponse.json(summary({ window: "GW 6" }))),
          http.get("*/weeks/5", () =>
            HttpResponse.json(
              summary({
                window: "GW 5",
                weeks: { week: 5, current: 6, first: 1, last: 38 },
                headline: [{ label: "Final", value: "42 – 30", tone: "good", url: "", better: null, hint: "" }],
                result: { outcome: "won", margin: 12, won: null, lost: null, tied: null },
              }),
            ),
          ),
        );

        const props = Effect.map(Router.props(AppRoute), ({ route }) => ({ competition, league: leagueOf("L1"), route }));

        const play = yield* HtmlPlay.make(MatchupPanel, props);

        const name = "Open Gameweek 5";

        assert.include(play.root.text(), "W by 12");

        assert.notInclude(play.root.text(), "Final 42 – 30");

        yield* play.click(HtmlLocator.role("button", { name }));

        const { route } = yield* Router.props(AppRoute);

        assert.include(JSON.stringify(route), '"week":5');
      }),
    );
  });
});

describe("the wire's rising role", () => {
  const competition = competitionOf({ key: "nba-yahoo", reads_trends: true });

  const board = {
    recent: "last 5 games",
    season: "season",
    watchable: true,
    wire_rising: 2,
    wire_breakouts: 1,
    trends: [trendOf("ware", { name: "Kel'el Ware" }), trendOf("jovic", { name: "Nikola Jovic", breakout: false })],
  };

  const open = (actions: Action[]) => {
    server.use(
      http.get("*/api/capabilities", () => HttpResponse.json({ ai: false })),
      http.get("*/untouchables", () => HttpResponse.json({ player_ids: [] })),
      http.get("*/week", () => HttpResponse.json(summary({ actions }))),
      http.get("*/players/trends", () => HttpResponse.json(board)),
    );

    return HtmlPlay.make(
      MatchupPanel,
      Effect.map(Router.props(AppRoute), ({ route }) => ({ competition, league: leagueOf("L1"), route })),
    );
  };

  it.layer(page("/nba-yahoo/L1"), { buildPerTest: true })("under the to-do list", (it) => {
    it.effect("names the top one, opening the trends", () =>
      Effect.gen(function* () {
        const play = yield* open([]);

        yield* play
          .expect(HtmlLocator.role("link", { name: "Breaking out: Kel'el Ware. Open usage trends" }))
          .toHaveAttribute("href", "/nba-yahoo/L1/trends");
      }),
    );

    it.effect("passes over one the to-do list already names", () =>
      Effect.gen(function* () {
        const ware = {
          side: "in" as const,
          player_id: "ware",
          name: "Kel'el Ware",
          position: "C",
          team: "MIA",
          held: "free agent" as const,
          figures: [],
          as_of: null,
        };

        const play = yield* open([actionOf({ key: "add-ware", players: [ware] })]);

        yield* play.expect(HtmlLocator.role("link", { name: "Rising role: Nikola Jovic. Open usage trends" })).toExist();

        yield* play.expect(HtmlLocator.role("link", { name: /Kel'el Ware\. Open usage trends/ })).toBeAbsent();
      }),
    );
  });
});

describe("a points week's score card", () => {
  const competition = competitionOf({ key: "nfl" });

  type Contest = NonNullable<Summary["contest"]>;

  const contest = (moves: Contest["moves"]): Contest => ({
    format: "points",
    win: 0.61,
    margin: { low: -12, median: 3.3, high: 18 },
    lines: [],
    moves,
    games_mine: 11,
    games_theirs: 11,
  });

  function serving(moves: Contest["moves"]) {
    server.use(
      http.get("*/api/capabilities", () => HttpResponse.json({ ai: false })),
      http.get("*/week", () =>
        HttpResponse.json(
          summary({
            headline: [{ label: "Win chance", value: "61% · margin -12 to +18", tone: "good", url: "", better: null, hint: "" }],
            contest: contest(moves),
          }),
        ),
      ),
      http.get("*/untouchables", () => HttpResponse.json({ player_ids: [] })),
    );
  }

  const props = Effect.map(Router.props(AppRoute), ({ route }) => ({ competition, league: leagueOf("L1"), route }));

  it.layer(page("/nfl/L1"), { buildPerTest: true })("with the chance in the strip", (it) => {
    it.effect("is left out with no move to turn the margin: the strip already says it", () =>
      Effect.gen(function* () {
        serving([]);

        const play = yield* HtmlPlay.make(MatchupPanel, props);

        yield* TestHost.settle;

        assert.include(play.root.text(), "61% · margin -12 to +18");

        assert.notInclude(play.root.text(), "61% to win");
      }),
    );

    it.effect("shows the moves that raise the chance", () =>
      Effect.gen(function* () {
        serving([{ key: "s", title: "Start X over Y", flips: [], costs: [], win_change: 0.03, day: null }]);

        const play = yield* HtmlPlay.make(MatchupPanel, props);

        yield* TestHost.settle;

        assert.include(play.root.text(), "↳ Start X over Y");
      }),
    );
  });
});

describe("a playoff week", () => {
  const competition = competitionOf({ key: "nfl" });
  const props = Effect.map(Router.props(AppRoute), ({ route }) => ({ competition, league: leagueOf("L1"), route }));

  it.layer(page("/nfl/L1"), { buildPerTest: true })("with no opponent", (it) => {
    it.effect("says what the bracket holds in its place, and not that there is none", () =>
      Effect.gen(function* () {
        server.use(
          http.get("*/api/capabilities", () => HttpResponse.json({ ai: false })),
          http.get("*/untouchables", () => HttpResponse.json({ player_ids: [] })),
          http.get("*/week", () =>
            HttpResponse.json(
              summary({ bracket: { round: "Quarterfinals", standing: "bye", consolation: false, note: "Bye" } }),
            ),
          ),
        );

        const play = yield* HtmlPlay.make(MatchupPanel, props);

        yield* TestHost.settle;

        assert.include(play.root.text(), "Quarterfinals · Bye");

        assert.notInclude(play.root.text(), "No opponent");
      }),
    );
  });
});
