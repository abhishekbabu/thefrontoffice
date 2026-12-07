import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect, Option } from "effect";
import { http, HttpResponse } from "msw";
import { AppRoute } from "@/lib/route";
import { TrendsPanel } from "@/panels/Trends";
import { competitionOf, leagueOf } from "@/test/leagues";
import { page } from "@/test/play";
import { server } from "@/test/server";
import type { components } from "@/lib/schema";
import { trendOf } from "@/test/trends";

const AT = "/nba-yahoo/L1/trends";

const TRENDING = competitionOf({ key: "nba-yahoo", reads_trends: true });

type UsageTrends = components["schemas"]["UsageTrends"];

const ROLE: components["schemas"]["RoleDependence"] = {
  direction: "boosted",
  teammates: [{ name: "Tyler Herro", player_id: "", position: "SG", status: "O", expected_return: null }],
  back: false,
  measure: "pts",
  without: 14,
  games: 4,
  alongside: 8,
  alongside_games: 10,
  label: "Without Tyler Herro (SG, O)",
  figures: "14.0/game in 4 games · 8.0 with",
  tone: "good",
};

const BOARD: UsageTrends = {
  recent: "last 5 games",
  season: "season",
  watchable: true,
  wire_rising: 23,
  wire_breakouts: 4,
  trends: [
    trendOf("ware", { name: "Kel'el Ware", reason: ROLE }),
    trendOf("jovic", { name: "Nikola Jovic", breakout: false, new_starter: true, start_source: "inferred" }),
    trendOf("mine", { name: "Your Guard", held: "mine", breakout: false, rising: false }),
  ],
};

const open = (board: UsageTrends = BOARD) => {
  server.use(
    http.get("*/players/trends", () => HttpResponse.json(board)),
    http.get("*/watchlist", () => HttpResponse.json({ player_ids: [] })),
  );

  return HtmlPlay.make(TrendsPanel, { competition: TRENDING, league: leagueOf("L1"), route: Option.getOrThrow(AppRoute.parse(AT)) });
};

describe("usage trends", () => {
  it.layer(page(AT), { buildPerTest: true })("the board", (it) => {
    it.effect("opens on the rising roles on your wire, then one line each with why and Add or Watch", () =>
      Effect.gen(function* () {
        const play = yield* open();

        assert.include(play.root.text(), "23 rising roles on your wire, 4 breaking out");

        assert.include(play.root.text(), "New starter");

        // A start no box score named is said to be inferred.
        yield* play
          .expect(
            HtmlLocator.role("button", {
              name: "New starter. Started each of his recent games after mostly coming off the bench (inferred from playing time)",
            }),
          )
          .toExist();

        yield* play.expect(HtmlLocator.role("button", { name: "Add Kel'el Ware: open him" })).toExist();

        yield* play.expect(HtmlLocator.label("Min up, 21 to 31")).toExist();

        assert.include(play.root.text(), "boost: Herro out");

        yield* play.expect(HtmlLocator.role("button", { name: "Your Guard" })).toBeAbsent();
      }),
    );

    it.effect("narrows to your own players, who carry no Add", () =>
      Effect.gen(function* () {
        const play = yield* open();

        yield* play.click(HtmlLocator.role("button", { name: "Mine" }));

        yield* play.expect(HtmlLocator.role("button", { name: "Your Guard" })).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: "Kel'el Ware" })).toBeAbsent();

        yield* play.expect(HtmlLocator.role("button", { name: /^Add / })).toBeAbsent();
      }),
    );

    it.effect("offers no star where free agents cannot be watched", () =>
      Effect.gen(function* () {
        const play = yield* open({ ...BOARD, watchable: false });

        yield* play.expect(HtmlLocator.role("button", { name: "Add Kel'el Ware: open him" })).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: /watch/i })).toBeAbsent();
      }),
    );

    it.effect("says once where the wire has no rising role", () =>
      Effect.gen(function* () {
        const play = yield* open({ ...BOARD, trends: [], wire_rising: 0, wire_breakouts: 0 });

        assert.include(play.root.text(), "No rising roles on your wire");

        assert.notInclude(play.root.text(), "on the wire");
      }),
    );
  });
});
