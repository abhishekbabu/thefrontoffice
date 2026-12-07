import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect, Option } from "effect";
import { http, HttpResponse } from "msw";
import { AppRoute } from "@/lib/route";
import { SeasonPanel } from "@/panels/Season";
import { competitionOf, leagueOf } from "@/test/leagues";
import { page } from "@/test/play";
import { luck } from "@/test/season";
import { server } from "@/test/server";

const competition = competitionOf({ key: "nba-yahoo", reads_luck: true });
const league = leagueOf("L1");
const AT = "/nba-yahoo/L1/season";

describe("Season", () => {
  it.layer(page(AT), { buildPerTest: true })("the tab", (it) => {
    it.effect("opens on the verdict and the strip, then the bench, the league behind an expand", () =>
      Effect.gen(function* () {
        server.use(http.get("*/luck", () => HttpResponse.json(luck())));

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(SeasonPanel, { competition, league, route });

        yield* play.expect(Locator.text("2-4 with a .500 all-play")).toExist();

        const text = play.root.text();

        assert.include(text, "Unlucky");

        assert.include(text, "90%");

        assert.include(text, "Left on the bench");

        assert.include(text, "23 starts");

        assert.include(text, "Buzelis");

        assert.include(text, "All 4 ›");

        assert.include(text, "League luck · 2 teams");

        assert.isTrue(text.indexOf("2-4 with") < text.indexOf("Left on the bench"));

        assert.isTrue(text.indexOf("Left on the bench") < text.indexOf("League luck"));

        yield* play.expect(HtmlLocator.role("link", { name: "Season" })).toExist();
      }),
    );

    it.effect("shows no bench where lineups cannot be read", () =>
      Effect.gen(function* () {
        server.use(http.get("*/luck", () => HttpResponse.json(luck({ lineup: null, benched: [] }))));

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(SeasonPanel, { competition, league, route });

        yield* play.expect(Locator.text("2-4 with a .500 all-play")).toExist();

        assert.notInclude(play.root.text(), "Left on the bench");
      }),
    );

    it.effect("says so before any week is settled", () =>
      Effect.gen(function* () {
        server.use(
          http.get("*/luck", () =>
            HttpResponse.json(luck({ weeks: 0, through: null, fortune: null, teams: [], lineup: null, benched: [] })),
          ),
        );

        const route = Option.getOrThrow(AppRoute.parse(AT));
        const play = yield* HtmlPlay.make(SeasonPanel, { competition, league, route });

        yield* play.expect(Locator.text("No week settled yet")).toExist();
      }),
    );
  });
});
