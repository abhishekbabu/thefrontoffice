import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { http, HttpResponse } from "msw";
import type { Inbox } from "@/lib/queries/inbox";
import type { League } from "@/lib/types";
import { Landing, LandingEvents } from "@/panels/Landing";
import { actionOf } from "@/test/actions";
import { competitionOf } from "@/test/leagues";
import { page } from "@/test/play";
import { server } from "@/test/server";

// Only what the landing page reads; the rest of a competition is other pages' business.
const NFL = competitionOf({ key: "nfl-sleeper", label: "NFL", configured: true, blocked: null });
const LEAGUE: League = { league_id: "900", name: "Work League", detail: "3 of 12", url: "https://sleeper.example/900", public: false };

const NOTHING: Inbox = { items: [], leagues: [], failures: [] };

const landingWith = (inbox: Inbox) =>
  Effect.gen(function* () {
    server.use(
      http.get("*/api/competitions/nfl-sleeper/leagues", () => HttpResponse.json([LEAGUE])),
      http.get("*/api/inbox", () => HttpResponse.json(inbox)),
    );

    return yield* HtmlPlay.make(Landing, { competitions: [NFL] });
  });

const landing = landingWith(NOTHING);

const ITEM = { key: "nfl-sleeper", league_id: "900", league: "Work League", action: actionOf({ key: "swap:a:b", title: "Start A over B" }) };

describe("the landing page", () => {
  it.layer(page(), { buildPerTest: true })("leagues", (it) => {
    it.effect("never puts the link to the platform inside the button that opens the league", () =>
      Effect.gen(function* () {
        const play = yield* landing;

        yield* play.expect(HtmlLocator.role("link")).toHaveAttribute("href", LEAGUE.url);

        yield* play.expect(Locator.inside(HtmlLocator.role("button"), HtmlLocator.role("link"))).toBeAbsent();

        yield* play.expect(Locator.inside(HtmlLocator.role("link"), HtmlLocator.role("button"))).toBeAbsent();
      }),
    );

    it.effect("opens the league from its row", () =>
      Effect.gen(function* () {
        const play = yield* landing;

        yield* play.click(HtmlLocator.role("button", { name: /Work League/ }));

        assert.deepStrictEqual(play.root.emitted, [LandingEvents.Picked({ competition: NFL, league: LEAGUE })]);
      }),
    );
  });
});

describe("the inbox", () => {
  it.layer(page(), { buildPerTest: true })("across leagues", (it) => {
    it.effect("opens the league an item is from", () =>
      Effect.gen(function* () {
        const play = yield* landingWith({ items: [ITEM], leagues: [], failures: [] });

        yield* play.click(HtmlLocator.role("button", { name: /Start A over B/ }));

        assert.deepStrictEqual(play.root.emitted, [LandingEvents.Picked({ competition: NFL, league: LEAGUE })]);
      }),
    );

    it.effect("counts down to an item's near lock", () =>
      Effect.gen(function* () {
        const at = new Date(Date.now() + 90 * 60_000 - 30_000).toISOString();
        const locking = { ...ITEM, action: { ...ITEM.action, when: "Sun", deadline: { at, locks: "kickoff" } } };
        const play = yield* landingWith({ items: [locking], leagues: [], failures: [] });

        yield* play.expect(HtmlLocator.role("button", { name: /Start A over B/ })).toHaveText(/1h 30m/);
      }),
    );

    it.effect("shows a league that failed beside the items that came back", () =>
      Effect.gen(function* () {
        const play = yield* landingWith({
          items: [ITEM],
          leagues: [],
          failures: [
            { key: "nfl-sleeper", league_id: "901", league: "Home League", error: { detail: "Sleeper is down.", code: "platform_unavailable", remedy: null } },
          ],
        });

        yield* play.expect(HtmlLocator.role("alert")).toHaveText(/Sleeper is down/);

        const text = play.root.text();

        assert.isTrue(["Start A over B", "Home League"].every((said) => text.includes(said)));
      }),
    );
  });
});
