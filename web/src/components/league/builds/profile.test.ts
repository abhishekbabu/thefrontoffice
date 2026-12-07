import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, expect, it } from "@effect/vitest";
import { Effect } from "effect";
import { http, HttpResponse } from "msw";
import { CategoryProfile, record, verdict } from "@/components/league/builds/profile";
import type { Answer, LeagueApi } from "@/lib/queries/cache";
import { page } from "@/test/play";
import { server } from "@/test/server";

type Profile = Answer<LeagueApi["profile"]>;

const total = (name: string, won: number, lost: number, tied = 0) => ({ name, won, lost, tied });

const SIX: Profile = {
  weeks: [
    { week: 1, label: "Week 1", results: { "FG%": "lost", PTS: "won", AST: "lost" } },
    { week: 2, label: "Week 2", results: { "FG%": "lost", PTS: "won", AST: "drawn" } },
  ],
  totals: [total("FG%", 0, 2), total("PTS", 2, 0), total("AST", 0, 1, 1)],
};

function shown(profile: Profile) {
  server.use(http.get("*/season/profile", () => HttpResponse.json(profile)));

  return HtmlPlay.make(CategoryProfile, { competition: "nba-yahoo", league: "L1" });
}

it.layer(page(), { buildPerTest: true })("the category profile", (it) => {
  it.effect("opens on the categories lost most weeks, then each category's record", () =>
    Effect.gen(function* () {
      const play = yield* shown(SIX);

      const text = play.root.text();

      assert.include(text, "Losing FG% most weeks");

      assert.include(text, "0-2");

      assert.include(text, "0-1-1");

      assert.notInclude(text, "Week 1");
    }),
  );

  it.effect("shows the weeks, each category a letter, behind All weeks", () =>
    Effect.gen(function* () {
      const play = yield* shown(SIX);

      yield* play.click(HtmlLocator.role("button", { name: "All weeks ›" }));

      yield* play.expect(HtmlLocator.role("table")).toHaveText(/Week 1.*L.*W.*L/);

      yield* play.expect(HtmlLocator.label("Week 2 AST: tied")).toHaveText("T");
    }),
  );

  it.effect("shows nothing in a points league", () =>
    Effect.gen(function* () {
      const play = yield* shown({ weeks: [], totals: [] });

      assert.strictEqual(play.root.text(), "");
    }),
  );
});

describe("a category's season in words", () => {
  it("says a record, a tie only where there was one", () => {
    expect(record(total("PTS", 4, 2))).toBe("4-2");
    expect(record(total("PTS", 4, 1, 1))).toBe("4-1-1");
  });

  it("names every category lost two weeks in three or more, or that none is", () => {
    expect(verdict([total("FG%", 1, 5), total("AST", 1, 5), total("ST", 2, 4), total("PTS", 4, 2)])).toBe(
      "Losing FG%, AST and ST most weeks",
    );

    expect(verdict([total("PTS", 4, 2)])).toBe("No category lost most weeks");
  });
});
