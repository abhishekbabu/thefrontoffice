import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { http, HttpResponse } from "msw";
import { describe as group, expect, it as fact } from "vitest";
import { FreshnessBanner, freshnessLine } from "@/components/league/freshness/banner";
import type { Freshness } from "@/lib/queries/freshness";
import { competitionOf } from "@/test/leagues";
import { page, showing } from "@/test/play";
import { server } from "@/test/server";

const now = new Date(2026, 11, 4, 12, 0);
const hoursAgo = (hours: number) => new Date(now.getTime() - hours * 3_600_000).toISOString();

const fresh = (extra: Partial<Freshness> & Pick<Freshness, "session">): Freshness => ({
  as_of: null,
  synced_at: null,
  stale: 0,
  renews: false,
  sync_due: false,
  ...extra,
});

group("the freshness line", () => {
  fact("reads a capture by the sync's age and offers the sync", () => {
    const line = freshnessLine(fresh({ session: "capture", synced_at: hoursAgo(3), stale: 12 }), now);

    expect([line.detail, line.variant, line.action]).toEqual(["synced 3h ago · 12 stale", "warn", "sync"]);
  });

  fact("asks for a sync in so many words once one is due", () => {
    const line = freshnessLine(fresh({ session: "capture", synced_at: hoursAgo(2), sync_due: true }), now);

    expect([line.state, line.variant, line.action]).toEqual(["Sync needed", "warn", "sync"]);
  });

  fact("reads a session by its last read and offers a refresh", () => {
    const line = freshnessLine(fresh({ session: "ok", as_of: hoursAgo(0) }), now);

    expect([line.detail, line.variant, line.action]).toEqual(["read just now", "ok", "refresh"]);
  });

  fact("fails an expired session, renewed in a click where it can be", () => {
    expect(freshnessLine(fresh({ session: "expired", renews: true }), now)).toMatchObject({
      state: "Session expired",
      variant: "fail",
      action: "renew",
    });

    expect(freshnessLine(fresh({ session: "expired" }), now).action).toBe("settings");
  });

  fact("offers nothing on a live read", () => {
    expect(freshnessLine(fresh({ session: "live", as_of: hoursAgo(0) }), now)).toMatchObject({
      state: "Live",
      detail: "",
      action: null,
    });
  });
});

const competition = competitionOf({ key: "nba-yahoo", platform: "yahoo", dates_reads: true });

const banner = showing((h) => FreshnessBanner(h, { key: "banner", props: { competition, league: "478.l.1" } }));

describe("FreshnessBanner", () => {
  it.layer(page(), { buildPerTest: true })("on the page", (it) => {
    it.effect("syncs a session-read league by reading it again", () =>
      Effect.gen(function* () {
        const asked: string[] = [];

        server.use(
          http.get("*/freshness", () => HttpResponse.json(fresh({ session: "ok", as_of: new Date().toISOString() }))),
          http.post("*/refresh", ({ request }) => {
            asked.push(new URL(request.url).pathname);

            return HttpResponse.json({ dropped: 4 });
          }),
        );

        const play = yield* HtmlPlay.make(banner, {});

        yield* play.click(HtmlLocator.role("button", { name: /^Sync now/ }));

        assert.deepStrictEqual(asked, ["/api/competitions/nba-yahoo/leagues/478.l.1/refresh"]);
      }),
    );

    it.effect("says an expired session as an alert, with the renewal", () =>
      Effect.gen(function* () {
        server.use(http.get("*/freshness", () => HttpResponse.json(fresh({ session: "expired", renews: true }))));

        const play = yield* HtmlPlay.make(banner, {});

        yield* play.expect(HtmlLocator.role("alert")).toHaveText(/Session expired/);

        yield* play.expect(HtmlLocator.role("button", { name: "Refresh from Ardia" })).toExist();
      }),
    );
  });
});
