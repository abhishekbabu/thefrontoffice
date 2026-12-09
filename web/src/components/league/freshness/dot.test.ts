import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { HttpResponse } from "msw";
import { FreshnessDot } from "@/components/league/freshness/dot";
import type { Freshness } from "@/lib/queries/freshness";
import { competitionOf } from "@/test/leagues";
import { page } from "@/test/play";
import { http, server } from "@/test/server";

const competition = competitionOf({ key: "nba-yahoo", dates_reads: true });

const fresh = (extra: Partial<Freshness> & Pick<Freshness, "session">): Freshness => ({
  as_of: null,
  synced_at: null,
  stale: 0,
  stale_reads: [],
  renews: false,
  sync_due: false,
  syncs: false,
  ...extra,
});

const answering = (freshness: Freshness) =>
  Effect.gen(function* () {
    server.use(http.get("*/freshness", () => HttpResponse.json(freshness)));

    return yield* HtmlPlay.make(FreshnessDot, { competition, league: "478.l.1" });
  });

describe("the freshness dot", () => {
  it.layer(page(), { buildPerTest: true })("on a phone", (it) => {
    it.effect("names the state in words, where the dot carries it only as a color", () =>
      Effect.gen(function* () {
        const play = yield* answering(fresh({ session: "live" }));

        yield* play.expect(HtmlLocator.role("button", { name: "Live" })).toExist();
      }),
    );

    it.effect("opens the banner, with its way to fix a lapsed session", () =>
      Effect.gen(function* () {
        const play = yield* answering(fresh({ session: "expired", renews: true }));

        yield* play.click(HtmlLocator.role("button", { name: /^Session expired/ }));

        yield* play.expect(HtmlLocator.role("alert")).toExist();
      }),
    );
  });
});
