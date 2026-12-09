import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect, Option } from "effect";
import { HttpResponse } from "msw";
import type { MovePlan } from "@/lib/queries/planner";
import { AppRoute } from "@/lib/route";
import { PlannerPanel } from "@/panels/Planner";
import { competitionOf, leagueOf } from "@/test/leagues";
import { page } from "@/test/play";
import { PLAN } from "@/test/plans";
import { http, server } from "@/test/server";

const AT = "/premier-league-fpl/900/planner";

const PLANNED = competitionOf({ key: "premier-league-fpl", plans_moves: true, week_word: "gameweek" });

const open = (plan: MovePlan) => {
  server.use(http.get("*/moves/suggested", () => HttpResponse.json(plan)));

  return HtmlPlay.make(PlannerPanel, {
    competition: PLANNED,
    league: leagueOf("900"),
    route: Option.getOrThrow(AppRoute.parse(AT)),
  });
};

describe("the planner", () => {
  it.layer(page(AT), { buildPerTest: true })("a plan over four gameweeks", (it) => {
    it.effect("opens on what the plan gains, then a line a gameweek, the answer before the table", () =>
      Effect.gen(function* () {
        const play = yield* open(PLAN);

        yield* play.expect(Locator.text("+31.6 pts over GW15–18 vs no moves")).toExist();

        const text = play.root.text();

        assert.isBelow(text.indexOf("+31.6 pts"), text.indexOf("GW15Wirtz"));

        assert.include(text, "1 FT, next −4 · £0.8m · Chips: Free Hit, Bench Boost");

        assert.include(text, "GW16roll1");

        assert.include(text, "GW17—2Bench Boost71.4");
      }),
    );

    it.effect("says what making every move now gains, and keeps the options behind Compare", () =>
      Effect.gen(function* () {
        const play = yield* open(PLAN);

        yield* play.expect(Locator.text("Transfer now +22.4")).toExist();

        yield* play.expect(Locator.text("Compare (2)")).toExist();

        assert.include(play.root.text(), "Option 2");
      }),
    );

    it.effect("links back to the other Players modes, itself marked current", () =>
      Effect.gen(function* () {
        const play = yield* open(PLAN);

        yield* play.expect(HtmlLocator.role("link", { name: "Planner" })).toHaveAttribute("aria-current", "page");
      }),
    );

    it.effect("says when there is nothing left to plan", () =>
      Effect.gen(function* () {
        const play = yield* open({ ...PLAN, span: "", best: { gain: 0, steps: [] }, now: null, alternatives: [] });

        yield* play.expect(Locator.text("Nothing left to plan")).toExist();
      }),
    );
  });
});
