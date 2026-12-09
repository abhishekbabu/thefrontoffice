import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, it } from "@effect/vitest";
import { Html } from "@effect/ui/html";
import { Effect, Schema } from "effect";
import { HttpResponse } from "msw";
import { LeagueHeader } from "@/components/league/page-header";
import { GetWeek } from "@/lib/queries/week";
import type { League } from "@/lib/types";
import { competitionOf } from "@/test/leagues";
import { page, showing } from "@/test/play";
import { http, server } from "@/test/server";

const competition = competitionOf({ key: "nba-yahoo", refreshes: true });
const league: League = { league_id: "478.l.1", name: "GM 3", detail: "", url: "", public: false };

const refresh = HtmlLocator.role("button", { name: /^Refresh/ });

/** Something on the page reading the league's week, as the matchup does. */
const ReadingWeek = Html.component({
  name: "ReadingWeek",
  model: Schema.Null,
  message: Schema.Never,
  queries: { week: { query: GetWeek, args: () => ({ competition: competition.key, league: league.league_id }) } },
}).make({ init: () => null, update: ($) => $.model, view: (h) => h.div() });

describe("LeagueHeader", () => {
  it.layer(page(), { buildPerTest: true })("refreshing", (it) => {
    it.effect("asks the server to read the league again", () =>
      Effect.gen(function* () {
        const asked: string[] = [];

        server.use(
          http.delete("*/cache", ({ request }) => {
            asked.push(new URL(request.url).pathname);

            return HttpResponse.json({ dropped: 4 });
          }),
        );

        const play = yield* HtmlPlay.make(showing((h) => LeagueHeader(h, { competition, league })), {});

        yield* play.click(refresh);

        assert.deepStrictEqual(asked, ["/api/competitions/nba/platforms/yahoo/leagues/478.l.1/cache"]);
      }),
    );

    it.effect("asks again for every answer about the league on the page", () =>
      Effect.gen(function* () {
        let weeks = 0;

        server.use(
          http.delete("*/cache", () => HttpResponse.json({ dropped: 4 })),
          http.get("*/week", () => {
            weeks++;

            return HttpResponse.json({});
          }),
        );

        const play = yield* HtmlPlay.make(
          showing((h) => h.div(LeagueHeader(h, { competition, league }), ReadingWeek(h, { key: "week" }))),
          {},
        );

        yield* play.click(refresh);

        assert.strictEqual(weeks, 2);
      }),
    );

    it.effect("says why a refresh failed in its own name", () =>
      Effect.gen(function* () {
        server.use(
          http.delete("*/cache", () =>
            HttpResponse.json({ detail: "Could not drop cached reads.", code: "cache_unwritable", remedy: null }, { status: 500 }),
          ),
        );

        const play = yield* HtmlPlay.make(showing((h) => LeagueHeader(h, { competition, league })), {});

        yield* play.click(refresh);

        yield* play.expect(refresh).toHaveAccessibleName(/Could not drop cached reads\./);
      }),
    );

    it.effect("offers no refresh where the competition cannot", () =>
      Effect.gen(function* () {
        const play = yield* HtmlPlay.make(
          showing((h) => LeagueHeader(h, { competition: { ...competition, refreshes: false }, league })),
          {},
        );

        yield* play.expect(refresh).toBeAbsent();
      }),
    );

    it.effect("leaves the refresh to the freshness banner where the league has one, so a page has one", () =>
      Effect.gen(function* () {
        // The league dates its reads, so the header shows how fresh they are.
        server.use(
          http.get("*/freshness", () =>
            HttpResponse.json({
              session: "ok",
              as_of: null,
              synced_at: null,
              stale: 0,
              stale_reads: [],
              renews: false,
              sync_due: false,
              syncs: false,
            }),
          ),
        );

        const play = yield* HtmlPlay.make(
          showing((h) => LeagueHeader(h, { competition: { ...competition, dates_reads: true }, league })),
          {},
        );

        yield* play.expect(refresh).toBeAbsent();
      }),
    );
  });
});
