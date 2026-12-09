import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, expect, it } from "@effect/vitest";
import { Effect } from "effect";
import { HttpResponse } from "msw";
import { BuildCard, named, toggled } from "@/components/league/builds/build";
import type { Answer, LeagueApi } from "@/lib/queries/cache";
import { page } from "@/test/play";
import { http, server } from "@/test/server";

type Plan = Answer<LeagueApi["build"]>;

const NINE = ["FG%", "FT%", "3PTM", "PTS", "REB", "AST", "ST", "BLK", "TO"];

const plan = (over: Partial<Plan> = {}): Plan => ({
  categories: NINE,
  build: { punted: [] },
  fits: [
    { punted: ["FG%", "AST"], wins: 4.6, kept: 7, rate: 0.66 },
    { punted: ["ST"], wins: 4.9, kept: 8, rate: 0.61 },
    { punted: [], wins: 4.6, kept: 9, rate: 0.51 },
  ],
  source: "forecast",
  changes: [],
  ...over,
});

type Buys = Answer<LeagueApi["buildBuy"]>;

/** The card with `shown` on the server, and each build the card chose since; `buys` the trade it points to. */
function carded(shown: Plan, buys: Buys = { buys: [] }) {
  const chosen: unknown[] = [];

  server.use(
    http.get("*/build", () => HttpResponse.json(shown)),
    http.get("*/build/buys", () => HttpResponse.json(buys)),
    http.put("*/build", async ({ request }) => {
      // SAFETY: the card sends a Build, whose one field is `punted`.
      const body = (await request.json()) as { punted: string[] };

      chosen.push(body);

      return HttpResponse.json({ ...shown, build: body });
    }),
  );

  return HtmlPlay.make(BuildCard, { competition: "nba-yahoo", league: "L1" }).pipe(
    Effect.map((play) => ({ play, chosen })),
  );
}

const settle = Effect.promise(() => new Promise((resolve) => setTimeout(resolve, 50)));

it.layer(page(), { buildPerTest: true })("the build card", (it) => {
  it.effect("opens on the build the roster fits, then the next ones, one line each", () =>
    Effect.gen(function* () {
      const { play } = yield* carded(plan());

      const text = play.root.text();

      assert.include(text, "Your team fits punt FG% + AST");

      assert.include(text, "4.6 of 7");

      assert.include(text, "Punt ST");

      assert.include(text, "No punt");
    }),
  );

  it.effect("punts a category from its chip, in the league's order", () =>
    Effect.gen(function* () {
      const { play, chosen } = yield* carded(plan({ build: { punted: ["AST"] } }));

      yield* play.click(HtmlLocator.role("button", { name: "FG%: kept" }));

      yield* settle;

      assert.deepStrictEqual(chosen, [{ punted: ["FG%", "AST"] }]);
    }),
  );

  it.effect("applies the best fit in one click, and no longer offers it once applied", () =>
    Effect.gen(function* () {
      const { play, chosen } = yield* carded(plan());

      yield* play.click(HtmlLocator.role("button", { name: "Use it" }));

      yield* settle;

      assert.deepStrictEqual(chosen, [{ punted: ["FG%", "AST"] }]);

      yield* play.expect(HtmlLocator.role("button", { name: "Use it" })).toBeAbsent();
    }),
  );

  it.effect("says what the build changes, an add's climb and a sell's lost categories", () =>
    Effect.gen(function* () {
      const { play } = yield* carded(
        plan({
          build: { punted: ["AST"] },
          changes: [
            { kind: "add", player_id: "1", name: "Sam Merrill", places: 18, categories: ["3PTM"], team: "", team_id: "", gives: "" },
            { kind: "sell", player_id: "2", name: "Cam Spencer", places: 0, categories: ["AST"], team: "", team_id: "", gives: "" },
          ],
        }),
      );

      const text = play.root.text();

      assert.include(text, "Under punt AST");

      assert.include(text, "Sam Merrill");

      assert.include(text, "↑ 18 · 3PTM");

      assert.include(text, "AST lost");
    }),
  );

  it.effect("names one of yours to drop as a candidate, not a sell, while trades are closed", () =>
    Effect.gen(function* () {
      const { play } = yield* carded(
        plan({
          build: { punted: ["AST"] },
          changes: [
            { kind: "drop", player_id: "2", name: "Cam Spencer", places: 0, categories: ["AST"], team: "", team_id: "", gives: "" },
          ],
        }),
      );

      const text = play.root.text().toLowerCase();

      assert.include(text, "drop candidate");

      assert.notInclude(text, "sell");
    }),
  );

  it.effect("names the trade the build points to once it is found: who, from whom, for whom", () =>
    Effect.gen(function* () {
      const buy = {
        kind: "buy" as const,
        player_id: "9",
        name: "Ziaire Williams",
        places: 0,
        categories: ["REB"],
        team: "Lizzo",
        team_id: "t.2",
        gives: "Cam Spencer",
      };

      const { play } = yield* carded(plan({ build: { punted: ["AST"] } }), { buys: [buy] });

      yield* play.expect(Locator.text("Ziaire Williams")).toExist();

      assert.include(play.root.text(), "from Lizzo for Cam Spencer");
    }),
  );

  it.effect("shows nothing in a points league", () =>
    Effect.gen(function* () {
      const { play } = yield* carded(plan({ categories: [], fits: [] }));

      assert.strictEqual(play.root.text(), "");
    }),
  );
});

describe("a build in words", () => {
  it("names the categories punted, or none", () => {
    expect(named(["FG%", "AST"])).toBe("punt FG% + AST");
    expect(named([])).toBe("no punt");
  });

  it("toggles a category in or out, keeping the league's order", () => {
    expect(toggled(plan({ build: { punted: ["AST"] } }), "FG%")).toEqual(["FG%", "AST"]);
    expect(toggled(plan({ build: { punted: ["AST"] } }), "AST")).toEqual([]);
  });
});
