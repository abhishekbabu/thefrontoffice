import { Router } from "@effect/ui";
import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { HttpResponse } from "msw";
import { AppRoute } from "@/lib/route";
import type { League, PlayerCall, PlayerCard, PlayerPage } from "@/lib/types";
import { FreeAgentsPanel, withCalls } from "@/panels/FreeAgents";
import { actionOf } from "@/test/actions";
import { competitionOf } from "@/test/leagues";
import { page } from "@/test/play";
import { http, server } from "@/test/server";

const call = (player_id: string, decision: PlayerCall["decision"], stale = false): PlayerCall => ({
  player_id,
  decision,
  drop: "",
  reason: "",
  judged_at: null,
  stale,
});

describe("the calls a judging makes", () => {
  it("take the place of the kept ones on the same players and leave the rest", () => {
    const kept = [call("a", "PASS", true), call("b", "WATCH")];

    const merged = withCalls(kept, [call("a", "ADD"), call("c", "PASS")]);

    assert.deepStrictEqual(Object.fromEntries(merged.map((c) => [c.player_id, [c.decision, c.stale]])), {
      a: ["ADD", false],
      b: ["WATCH", false],
      c: ["PASS", false],
    });
  });
});

const competition = competitionOf({ key: "nfl-sleeper", judges_wire: true });
const league: League = { league_id: "R1", name: "Sunday Money", detail: "", url: "", public: false };

const card = (id: string): PlayerCard => ({
  player_id: id,
  club: "",
  helps: [],
  standing: {},
  this_week: null,
  range: null,
  columns: { Player: id },
  values: {},
  pickup: null,
  claim: null,
  ruled_out: false,
  lineup: null,
  folded: [],
  folded_over: "",
  expected_return: null,
  dependence: null,
  dependences: [],
  market: null,
  as_of: null,
  notes: {},
  tones: {},
  roles: { Player: "player" },
});

/** A page of the wire: `players` of `total`, fifty to a page. */
const wire = (players: PlayerCard[], total = players.length): PlayerPage => ({
  punted: [],
  players,
  picks: [],
  total,
  offset: 0,
  watchable: false,
  limit: 50,
  positions: ["WR", "TE"],
  views: [],
  budget: [],
  hints: {},
});

/** The wire's pages, asked with these offsets; a model configured that judges two at once. */
function answering(pages: PlayerPage, offsets: string[] = []) {
  server.use(
    http.get("*/capabilities", () => HttpResponse.json({ ai: true, limits: { judged: 2 } })),
    http.get("*/watchlist", () => HttpResponse.json({ player_ids: [] })),
    http.get("*/free-agents", ({ request }) => {
      offsets.push(new URL(request.url).searchParams.get("offset") ?? "");

      return HttpResponse.json(pages);
    }),
  );
}

const opened = Effect.gen(function* () {
  const route = yield* Router.currentRoute(AppRoute);

  return yield* HtmlPlay.make(FreeAgentsPanel, { competition, league, route });
});

describe("FreeAgents", () => {
  it.layer(page("/nfl-sleeper/R1/players"), { buildPerTest: true })("the wire", (it) => {
    it.effect("puts a judging's calls under their rows without reading them back", () =>
      Effect.gen(function* () {
        let reads = 0;

        answering(wire([card("a"), card("b"), card("c")]));

        server.use(
          http.get("*/free-agents/calls", () => {
            reads++;

            return HttpResponse.json([]);
          }),
          http.post("*/free-agents/calls", () => HttpResponse.json([{ ...call("a", "ADD"), drop: "z" }])),
        );

        const play = yield* opened;

        yield* play.click(HtmlLocator.role("button", { name: "Judge the first 2 shown" }));

        assert.include(play.root.text(), "Add, drop z");

        assert.strictEqual(reads, 1);
      }),
    );

    it.effect("marks each row as a to-do add is marked, streamer or keeper, with a star beside his name", () =>
      Effect.gen(function* () {
        const claim = { player_id: "a", clears: "2026-12-09", missed: 1, plays_before: true, label: "Clears Wed 9 Dec · misses 1 game", tone: "warning" as const };

        answering({ ...wire([{ ...card("a"), pickup: "keeper", claim }, { ...card("b"), pickup: "streamer" }]), watchable: true });

        server.use(
          http.get("*/free-agents/calls", () => HttpResponse.json([])),
          http.get("*/watchlist", () => HttpResponse.json({ player_ids: ["b"] })),
        );

        const play = yield* opened;

        yield* play.expect(HtmlLocator.role("button", { name: "Watching: stop" })).toExist();

        const text = play.root.text();

        assert.include(text, "Keeper");

        assert.include(text, "Streamer");

        yield* play.expect(HtmlLocator.role("button", { name: "Watch for a role opening" })).toExist();
      }),
    );

    it.effect("offers no star on a list nobody can watch", () =>
      Effect.gen(function* () {
        answering(wire([card("a")]));

        server.use(http.get("*/free-agents/calls", () => HttpResponse.json([])));

        const play = yield* opened;

        yield* play.expect(HtmlLocator.role("button", { name: "Watch for a role opening" })).toBeAbsent();
      }),
    );

    it.effect("says why a judging failed", () =>
      Effect.gen(function* () {
        answering(wire([card("a")]));

        server.use(
          http.get("*/free-agents/calls", () => HttpResponse.json([])),
          http.post("*/free-agents/calls", () =>
            HttpResponse.json({ detail: "The model is busy.", code: "ai_failed", remedy: null }, { status: 502 }),
          ),
        );

        const play = yield* opened;

        yield* play.click(HtmlLocator.role("button", { name: "Judge the first 1 shown" }));

        yield* play.expect(HtmlLocator.role("alert")).toExist();

        assert.include(play.root.text(), "The model is busy.");
      }),
    );

    it.effect("pages on, and starts again at the first page when the ask changes", () =>
      Effect.gen(function* () {
        const offsets: string[] = [];

        answering(wire([card("a")], 120), offsets);

        server.use(http.get("*/free-agents/calls", () => HttpResponse.json([])));

        const play = yield* opened;

        assert.include(play.root.text(), "Page 1 of 3");

        yield* play.click(HtmlLocator.role("button", { name: "Next page" }));

        assert.include(play.root.text(), "51-51 of 120");

        yield* play.click(HtmlLocator.role("button", { name: "WR" }));

        assert.deepStrictEqual(offsets, ["0", "50", "0"]);

        yield* play.click(HtmlLocator.role("button", { name: "Clear filters" }));

        yield* play.expect(HtmlLocator.role("button", { name: "Clear filters" })).toBeAbsent();
      }),
    );

    it.effect("leads with the to-do list's add, naming who it drops, topped up from the ranking", () =>
      Effect.gen(function* () {
        const out = { side: "out" as const, player_id: "z", name: "Rudy Gobert", position: "C", team: "MIN", held: "starter" as const, figures: [], as_of: null };
        const move = actionOf({ key: "add:a", player_id: "a", drop: "z", pickup: "streamer", swings: ["AST"], players: [out] });

        answering({ ...wire([card("a"), card("b"), card("c"), card("d")]), picks: [move] });

        server.use(http.get("*/free-agents/calls", () => HttpResponse.json([])));

        const play = yield* opened;
        const text = play.root.text();

        assert.include(text, "For your needs");

        assert.include(text, "drop Rudy Gobert");
      }),
    );

    it.effect("lists nobody on the Watchlist while nobody is starred, rather than everyone", () =>
      Effect.gen(function* () {
        answering({ ...wire([card("a")]), watchable: true });

        server.use(
          http.get("*/free-agents/calls", () => HttpResponse.json([])),
          http.get("*/watchlist", () => HttpResponse.json({ player_ids: [] })),
        );

        const play = yield* opened;

        yield* play.click(HtmlLocator.role("tab", { name: "Watchlist" }));

        assert.include(play.root.text(), "Nobody starred");
      }),
    );

    it.effect("folds the category columns away until asked for", () =>
      Effect.gen(function* () {
        const row = { ...card("a"), columns: { Player: "a", AST: "5.2", Min: "24" }, folded: ["AST"] };

        answering(wire([row]));

        server.use(http.get("*/free-agents/calls", () => HttpResponse.json([])));

        const play = yield* opened;

        assert.notInclude(play.root.text(), "5.2");

        yield* play.click(HtmlLocator.role("button", { name: "Show category columns" }));

        assert.include(play.root.text(), "5.2");
      }),
    );
  });
});

describe("FreeAgents by need", () => {
  const needy = competitionOf({ key: "nba-yahoo", reads_needs: true });

  it.layer(page("/nba-yahoo/R1/players"), { buildPerTest: true })("a need picked", (it) => {
    it.effect("ranks the wire by that category alone", () =>
      Effect.gen(function* () {
        const sorts: string[] = [];

        server.use(
          http.get("*/capabilities", () => HttpResponse.json({ ai: false, limits: { judged: 2 } })),
          http.get("*/watchlist", () => HttpResponse.json({ player_ids: [] })),
          http.get("*/teams/needs", () =>
            HttpResponse.json([
              { team_id: "1", team: "Me", is_mine: true, format: "categories", weak: ["AST"], spare: [], fewer_wins: [], crunch: [] },
            ]),
          ),
          http.get("*/free-agents", ({ request }) => {
            sorts.push(new URL(request.url).searchParams.get("sort") ?? "");

            return HttpResponse.json(wire([card("a")]));
          }),
        );

        const route = yield* Router.currentRoute(AppRoute);
        const play = yield* HtmlPlay.make(FreeAgentsPanel, { competition: needy, league, route });

        yield* play.click(HtmlLocator.role("button", { name: "AST" }));

        assert.deepStrictEqual(sorts, ["needs", "AST"]);
      }),
    );

    it.effect("offers no chip for a need the build punts, and says the build once", () =>
      Effect.gen(function* () {
        server.use(
          http.get("*/capabilities", () => HttpResponse.json({ ai: false, limits: { judged: 2 } })),
          http.get("*/watchlist", () => HttpResponse.json({ player_ids: [] })),
          http.get("*/teams/needs", () =>
            HttpResponse.json([
              { team_id: "1", team: "Me", is_mine: true, format: "categories", weak: ["AST", "REB"], spare: [], fewer_wins: [], crunch: [] },
            ]),
          ),
          http.get("*/free-agents", () => HttpResponse.json({ ...wire([card("a")]), punted: ["AST"] })),
        );

        const route = yield* Router.currentRoute(AppRoute);
        const play = yield* HtmlPlay.make(FreeAgentsPanel, { competition: needy, league, route });

        yield* play.expect(HtmlLocator.role("button", { name: "REB" })).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: "AST" })).toBeAbsent();

        assert.lengthOf(play.root.text().split("Ranked under punt AST"), 2);
      }),
    );
  });
});
