import { HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect, Option } from "effect";
import { http, HttpResponse } from "msw";
import type { Accuracy } from "@/lib/queries/moves";
import { AppRoute } from "@/lib/route";
import { AccuracyPanel } from "@/panels/Accuracy";
import { competitionOf, leagueOf } from "@/test/leagues";
import { page } from "@/test/play";
import { server } from "@/test/server";

const NBA = competitionOf({ key: "nba-yahoo", forecasts: true, grades_calls: true });
const AT = "/nba-yahoo/L1/accuracy";

const ACCURACY: Accuracy = {
  since: "2026-12-01T18:00:00Z",
  weeks: {
    matchups: 35,
    brier: 0.19,
    drift: "right",
    buckets: [
      { low: 0.2, high: 0.3, matchups: 16, predicted: 0.25, won: 0.37, drift: "low" },
      { low: 0.7, high: 0.8, matchups: 19, predicted: 0.74, won: 0.74, drift: "right" },
    ],
  },
  categories: null,
  projections: null,
  replayed: null,
  history: [],
  pooled: null,
  pooled_leagues: 0,
  grades: [{ kind: "streamer", made: 12, graded: 10, hits: 7 }],
  calls: [
    {
      kind: "streamer",
      title: "Add Ware, drop Clarke",
      week: 8,
      at: "2026-12-03T18:00:00Z",
      hit: true,
      categories: ["BLK"],
      since: null,
      measure: null,
    },
  ],
};

const opened = (body: Accuracy) =>
  Effect.gen(function* () {
    server.use(http.get("*/accuracy", () => HttpResponse.json(body)));

    const route = Option.getOrThrow(AppRoute.parse(AT));

    return yield* HtmlPlay.make(AccuracyPanel, { competition: NBA, league: leagueOf("L1"), route });
  });

describe("the accuracy page", () => {
  it.layer(page(AT), { buildPerTest: true })("a league with settled weeks", (it) => {
    it.effect("opens on the verdict, then each bucket said beside won in words, then the call grades", () =>
      Effect.gen(function* () {
        const play = yield* opened(ACCURACY);

        const text = play.root.text();

        assert.include(text, "Win chances are well calibrated; 20–30% calls win more than said");

        assert.isBelow(text.indexOf("well calibrated"), text.indexOf("Said 20–30%"));

        assert.include(text, "too low");

        assert.include(text, "Streamers 12 · paid off 7 of 10");
      }),
    );

    it.effect("keeps every call behind an expand", () =>
      Effect.gen(function* () {
        const play = yield* opened(ACCURACY);

        yield* play.expect(Locator.text("All calls (1)")).toExist();
      }),
    );

    it.effect("names where the projections miss most, with every position behind an expand", () =>
      Effect.gen(function* () {
        const miss = { label: "TE", player_id: "", games: 9, miss: 6.04, lean: -0.4 };
        const play = yield* opened({ ...ACCURACY, projections: { source: "Sleeper", games: 30, positions: [miss], players: [] } });

        assert.include(play.root.text(), "Sleeper misses most at TE: 6.0 a game, −40%");

        yield* play.expect(Locator.text("Projection error")).toExist();
      }),
    );

    it.effect("puts the replay below the live verdict, labelled as replayed after the fact", () =>
      Effect.gen(function* () {
        const replayed = { matchups: 72, brier: 0.2, drift: "high" as const, buckets: [] };
        const play = yield* opened({ ...ACCURACY, replayed });

        const text = play.root.text();

        assert.include(text, "Replayed after the fact: 72 matchups, chances too high");

        assert.isBelow(text.indexOf("Win chances are well calibrated"), text.indexOf("Replayed after the fact"));
      }),
    );

    it.effect("counts the weeks replayed apart from those called, and marks each in the weeks behind an expand", () =>
      Effect.gen(function* () {
        const week = (n: number, replayed: boolean) => ({ week: n, win: 0.6, at: "2026-12-01T18:00:00Z", result: 1, categories: {}, category_results: {}, begun: false, replayed });
        const play = yield* opened({ ...ACCURACY, history: [week(3, false), week(2, true), week(1, true)] });

        assert.include(play.root.text(), "35 weeks settled · 2 replayed");

        yield* play.expect(Locator.text("All weeks (3)")).toExist();
      }),
    );

    it.effect("shows every league pooled, labelled as pooled, where this one is too thin", () =>
      Effect.gen(function* () {
        const pooled = { matchups: 41, brier: 0.2, drift: "right" as const, buckets: [] };
        const play = yield* opened({ ...ACCURACY, pooled, pooled_leagues: 3 });

        assert.include(play.root.text(), "Pooled across 3 leagues: 41 weeks, well calibrated");
      }),
    );

    it.effect("leads a league whose weeks are not forecast with where its projections miss, said once", () =>
      Effect.gen(function* () {
        const miss = { label: "MID", player_id: "", games: 12, miss: 2.5, lean: 0.1 };
        const projections = { source: "FPL xP", games: 12, positions: [miss], players: [] };
        const play = yield* opened({ ...ACCURACY, since: null, weeks: null, grades: [], calls: [], projections });

        const text = play.root.text();

        assert.include(text, "FPL xP misses most at MID: 2.5 a game, +10%");

        assert.strictEqual(text.split("misses most").length, 2);
      }),
    );

    it.effect("says it is too early where nothing is settled, and that nothing is kept before anything is", () =>
      Effect.gen(function* () {
        const early = yield* opened({ ...ACCURACY, weeks: { matchups: 0, brier: 0, drift: null, buckets: [] }, grades: [], calls: [] });

        assert.include(early.root.text(), "Too early");

        const none = yield* opened({ ...ACCURACY, since: null, weeks: null, grades: [], calls: [] });

        assert.include(none.root.text(), "Nothing kept yet");
      }),
    );
  });
});
