import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect, Option } from "effect";
import { http, HttpResponse } from "msw";
import { AppRoute } from "@/lib/route";
import { SeasonPanel } from "@/panels/Season";
import { competitionOf, leagueOf } from "@/test/leagues";
import { page } from "@/test/play";
import { injuries, luck } from "@/test/season";
import { server } from "@/test/server";

const competition = competitionOf({ key: "nba-yahoo", reads_luck: true });
const league = leagueOf("L1");
const AT = "/nba-yahoo/L1/season";

/** A points league's build and profile: nothing, and neither card shows. */
const POINTS = [
  http.get("*/build", () =>
    HttpResponse.json({ categories: [], build: { punted: [] }, fits: [], source: "forecast", changes: [] }),
  ),
  http.get("*/season/profile", () => HttpResponse.json({ weeks: [], totals: [] })),
  http.get("*/build/buy", () => HttpResponse.json({ buys: [] })),
];

/** A category league's: the build its roster fits, and two weeks of categories. */
const CATEGORIES = [
  http.get("*/build", () =>
    HttpResponse.json({
      categories: ["FG%", "PTS", "AST"],
      build: { punted: [] },
      fits: [{ punted: ["FG%"], wins: 1.4, kept: 2, rate: 0.7 }],
      source: "season",
      changes: [],
    }),
  ),
  http.get("*/build/buy", () => HttpResponse.json({ buys: [] })),
  http.get("*/season/profile", () =>
    HttpResponse.json({
      weeks: [{ week: 1, label: "Week 1", results: { "FG%": "lost", PTS: "won", AST: "won" } }],
      totals: [
        { name: "FG%", won: 0, lost: 1, tied: 0 },
        { name: "PTS", won: 1, lost: 0, tied: 0 },
        { name: "AST", won: 1, lost: 0, tied: 0 },
      ],
    }),
  ),
];

describe("Season", () => {
  it.layer(page(AT), { buildPerTest: true })("the tab", (it) => {
    it.effect("opens on the verdict and the strip, then the bench, the league behind an expand", () =>
      Effect.gen(function* () {
        server.use(...POINTS, http.get("*/luck", () => HttpResponse.json(luck())));

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(SeasonPanel, { competition, league, route });

        yield* play.expect(Locator.text("2-4 with a .500 all-play")).toExist();

        const text = play.root.text();

        assert.include(text, "Unlucky");

        assert.include(text, "90%");

        assert.include(text, "Lost to lineups");

        assert.include(text, "23 starts · 3 cats");

        assert.include(text, "L → W");

        assert.include(text, "Buzelis");

        assert.include(text, "All 4 ›");

        assert.include(text, "League luck · 2 teams");

        assert.isTrue(text.indexOf("2-4 with") < text.indexOf("Lost to lineups"));

        assert.isTrue(text.indexOf("Lost to lineups") < text.indexOf("League luck"));

        yield* play.expect(HtmlLocator.role("link", { name: "Season" })).toExist();
      }),
    );

    it.effect("says what injuries cost under the verdict, who was out behind its expand, and nothing where unread", () =>
      Effect.gen(function* () {
        server.use(...POINTS, http.get("*/luck", () => HttpResponse.json(luck({ injuries: injuries() }))));

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(SeasonPanel, { competition, league, route });

        yield* play.expect(Locator.text("2-4 with a .500 all-play")).toExist();

        const text = play.root.text();

        assert.include(text, "Injuries −2.0 cats/wk · flipped 2 of 6 wks");

        assert.include(text, "Jaren Jackson Jr.");

        assert.include(text, "17 out");

        assert.include(text, "17 starts");

        assert.isTrue(text.indexOf("Injuries") < text.indexOf("Lost to lineups"));
      }),
    );

    it.effect("shows no injury line where who was out cannot be read", () =>
      Effect.gen(function* () {
        server.use(...POINTS, http.get("*/luck", () => HttpResponse.json(luck())));

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(SeasonPanel, { competition, league, route });

        yield* play.expect(Locator.text("2-4 with a .500 all-play")).toExist();

        assert.notInclude(play.root.text(), "Injuries");
      }),
    );

    it.effect("shows no bench where lineups cannot be read", () =>
      Effect.gen(function* () {
        server.use(...POINTS, http.get("*/luck", () => HttpResponse.json(luck({ lineup: null, benched: [], costs: [] }))));

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(SeasonPanel, { competition, league, route });

        yield* play.expect(Locator.text("2-4 with a .500 all-play")).toExist();

        assert.notInclude(play.root.text(), "Lost to lineups");
      }),
    );

    it.effect("says so before any week is settled", () =>
      Effect.gen(function* () {
        server.use(
          ...POINTS,
          http.get("*/luck", () =>
            HttpResponse.json(luck({ weeks: 0, through: null, fortune: null, teams: [], lineup: null, benched: [], costs: [] })),
          ),
        );

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(SeasonPanel, { competition, league, route });

        yield* play.expect(Locator.text("No week settled yet")).toExist();
      }),
    );

    it.effect("in a category league, follows the luck with the build the roster fits, then each category's season", () =>
      Effect.gen(function* () {
        server.use(...CATEGORIES, http.get("*/luck", () => HttpResponse.json(luck())));

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(SeasonPanel, { competition, league, route });

        yield* play.expect(Locator.text("Your team fits punt FG%")).toExist();

        const text = play.root.text();

        assert.isTrue(text.indexOf("League luck") < text.indexOf("Your team fits punt FG%"));

        assert.isTrue(text.indexOf("Your team fits") < text.indexOf("Losing FG% most weeks"));
      }),
    );
  });
});
