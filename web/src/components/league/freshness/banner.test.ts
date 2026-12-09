import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { HttpResponse } from "msw";
import { describe as group, expect, it as fact } from "vitest";
import { FreshnessBanner, freshnessLine } from "@/components/league/freshness/banner";
import type { Freshness } from "@/lib/queries/freshness";
import { competitionOf } from "@/test/leagues";
import { page, showing } from "@/test/play";
import { http, server } from "@/test/server";

const now = new Date(2026, 11, 4, 12, 0);
const hoursAgo = (hours: number) => new Date(now.getTime() - hours * 3_600_000).toISOString();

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

group("the freshness line", () => {
  fact("reads a capture by the sync's age and offers the sync", () => {
    const line = freshnessLine(fresh({ session: "capture", synced_at: hoursAgo(3), stale: 12 }), now);

    expect([line.detail, line.stale, line.variant, line.action]).toEqual(["synced 3h ago", "12 stale", "warn", "sync"]);
  });

  fact("says which reads are stale and how old the oldest of each is", () => {
    const stale_reads = [
      { what: "rosters", count: 2, since: hoursAgo(5) },
      { what: "scoreboard", count: 1, since: hoursAgo(3) },
    ];

    const line = freshnessLine(fresh({ session: "ok", as_of: hoursAgo(0), stale: 3, stale_reads }), now);

    expect([line.stale, line.staleWhy]).toEqual(["3 stale", "rosters ×2 5h ago · scoreboard 3h ago"]);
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
          http.delete("*/cache", ({ request }) => {
            asked.push(new URL(request.url).pathname);

            return HttpResponse.json({ dropped: 4 });
          }),
        );

        const play = yield* HtmlPlay.make(banner, {});

        yield* play.click(HtmlLocator.role("button", { name: /^Sync now/ }));

        assert.deepStrictEqual(asked, ["/api/competitions/nba/platforms/yahoo/leagues/478.l.1/cache"]);
      }),
    );

    it.effect("where the server syncs itself, runs that sync for the league and asks the banner again once it is done", () =>
      Effect.gen(function* () {
        const started: string[] = [];
        let synced = false;
        let polled = 0;

        server.use(
          // Five stale until the sync has run, one after: the banner reads the second only if asked again.
          http.get("*/freshness", () =>
            HttpResponse.json(fresh({ session: "ok", as_of: new Date().toISOString(), stale: synced ? 1 : 5, syncs: true })),
          ),
          http.post("*/api/platforms/yahoo/sync", ({ request }) => {
            started.push(new URL(request.url).searchParams.get("league") ?? "");

            return HttpResponse.json({ status: "running", league: "478.l.1", stored: 0, started_at: null, finished_at: null, detail: "" });
          }),
          http.get("*/api/platforms/yahoo/sync", () => {
            polled += 1;

            synced = true;

            return HttpResponse.json({ status: "done", league: "478.l.1", stored: 5, started_at: null, finished_at: null, detail: "" });
          }),
          http.delete("*/cache", () => HttpResponse.error()),
        );

        const play = yield* HtmlPlay.make(banner, {});

        yield* play.expect(HtmlLocator.role("status")).toHaveText(/5 stale/);

        yield* play.click(HtmlLocator.role("button", { name: /^Sync now/ }));

        yield* play.expect(HtmlLocator.role("status")).toHaveText(/1 stale/);

        assert.deepStrictEqual(started, ["478.l.1"]);

        assert.isAbove(polled, 0);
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

    it.effect("names what is stale on the count, for hover and for a screen reader", () =>
      Effect.gen(function* () {
        const since = new Date(Date.now() - 2 * 3_600_000).toISOString();

        server.use(
          http.get("*/freshness", () =>
            HttpResponse.json(fresh({ session: "live", stale: 4, stale_reads: [{ what: "rosters", count: 4, since }] })),
          ),
        );

        const play = yield* HtmlPlay.make(banner, {});

        yield* play.expect(HtmlLocator.role("button", { name: /^4 stale: rosters ×4 2h ago/ })).toExist();
      }),
    );

    it.effect("carries the page's refresh where nothing else is offered, for a league that refreshes", () =>
      Effect.gen(function* () {
        server.use(http.get("*/freshness", () => HttpResponse.json(fresh({ session: "live", as_of: new Date().toISOString() }))));

        const refreshing = showing((h) =>
          FreshnessBanner(h, { key: "banner", props: { competition: { ...competition, refreshes: true }, league: "478.l.1" } }),
        );

        const play = yield* HtmlPlay.make(refreshing, {});

        yield* play.expect(HtmlLocator.role("button", { name: /^Refresh/ })).toExist();
      }),
    );
  });
});
