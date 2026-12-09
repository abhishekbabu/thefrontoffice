import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { http, HttpResponse } from "msw";
import type { LeagueBrief } from "@/components/league/inbox/sections";
import type { Inbox, InboxItem } from "@/lib/queries/inbox";
import type { League } from "@/lib/types";
import { Landing, LandingEvents } from "@/panels/Landing";
import { actionOf } from "@/test/actions";
import { competitionOf } from "@/test/leagues";
import { page } from "@/test/play";
import { server } from "@/test/server";

// Only what the landing page reads; the rest of a competition is other pages' business.
const NFL = competitionOf({ key: "nfl-sleeper", label: "NFL", configured: true, blocked: null });

const brief = (over: Partial<LeagueBrief> = {}): LeagueBrief => ({
  key: "nfl-sleeper",
  league_id: "900",
  league: "Work League",
  detail: "3 of 12",
  url: "https://sleeper.example/900",
  public: false,
  pinned: false,
  window: "Week 13",
  opponent: "Lizzo",
  race: "",
  record: "7-5",
  win: 0.12,
  budget: [],
  stream: null,
  ...over,
});

const WORK = brief();
const LEAGUE: League = { league_id: "900", name: "Work League", detail: "3 of 12", url: "https://sleeper.example/900", public: false };

const item = (key: string, over: Partial<InboxItem> = {}): InboxItem => ({
  key: "nfl-sleeper",
  league_id: "900",
  league: "Work League",
  action: actionOf({ key, title: `Start ${key}` }),
  ...over,
});

const landingWith = (inbox: Partial<Inbox>) =>
  Effect.gen(function* () {
    let pinned = "";

    server.use(
      http.get("*/api/inbox", () => HttpResponse.json({ items: [], leagues: [WORK], failures: [], ...inbox })),
      http.post("*/api/pins", async ({ request }) => {
        pinned = JSON.stringify(await request.json());

        return HttpResponse.json({ leagues: [] });
      }),
    );

    const play = yield* HtmlPlay.make(Landing, { competitions: [NFL] });

    return { play, pinned: () => pinned };
  });

describe("the landing page", () => {
  it.layer(page(), { buildPerTest: true })("league cards", (it) => {
    it.effect("never puts the link to the platform inside the button that opens the league", () =>
      Effect.gen(function* () {
        const { play } = yield* landingWith({});

        yield* play.expect(HtmlLocator.role("link")).toHaveAttribute("href", LEAGUE.url);

        yield* play.expect(Locator.inside(HtmlLocator.role("button"), HtmlLocator.role("link"))).toBeAbsent();
      }),
    );

    it.effect("opens the league from its card", () =>
      Effect.gen(function* () {
        const { play } = yield* landingWith({});

        yield* play.click(HtmlLocator.role("button", { name: /^Work League/ }));

        assert.deepStrictEqual(play.root.emitted, [LandingEvents.Picked({ competition: NFL, league: LEAGUE })]);
      }),
    );

    it.effect("heads a card with where the week stands", () =>
      Effect.gen(function* () {
        const { play } = yield* landingWith({});

        yield* play.expect(HtmlLocator.role("button", { name: /^Work League/ })).toHaveText(/vs Lizzo.*12%/);
      }),
    );

    it.effect("says your playoff race under the week where this week can settle it, and nothing where it cannot", () =>
      Effect.gen(function* () {
        const { play } = yield* landingWith({ leagues: [brief({ race: "You clinch with a win" })] });

        yield* play.expect(HtmlLocator.role("button", { name: /^Work League/ })).toHaveText(/12%.*You clinch with a win/);
      }),
    );

    it.effect("says a league with nothing due has nothing to do rather than leaving it out", () =>
      Effect.gen(function* () {
        const { play } = yield* landingWith({});

        assert.isTrue(play.root.text().includes("Nothing to do"));
      }),
    );

    it.effect("lists three items and leaves the rest to the league", () =>
      Effect.gen(function* () {
        const { play } = yield* landingWith({ items: ["a", "b", "c", "d", "e"].map((key) => item(key)) });

        yield* play.expect(HtmlLocator.role("button", { name: /Start c/ })).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: /Start d/ })).toBeAbsent();

        yield* play.click(HtmlLocator.role("button", { name: /\+2 more/ }));

        assert.deepStrictEqual(play.root.emitted, [LandingEvents.Picked({ competition: NFL, league: LEAGUE })]);
      }),
    );

    it.effect("folds the public leagues nobody pinned into one card, counting what is due now", () =>
      Effect.gen(function* () {
        const pub = (id: string) => brief({ league_id: id, league: `Public ${id}`, public: true });
        const now = { ...actionOf({ key: "x", title: "Start X" }), urgency: "now" as const };

        const { play } = yield* landingWith({
          leagues: [WORK, pub("1"), pub("2")],
          items: [item("x", { league_id: "1", league: "Public 1", action: now })],
        });

        const text = play.root.text();

        assert.isTrue(text.includes("2 public leagues · 1 now"));
      }),
    );

    it.effect("leads a card with its best add, said once, opening the league", () =>
      Effect.gen(function* () {
        const add = actionOf({
          key: "add-x",
          title: "Pick up X, drop Y",
          pickup: "streamer",
          gain: { value: 3.2, unit: "fpts", over: "" },
        });

        const { play } = yield* landingWith({
          leagues: [brief({ stream: add })],
          items: [item("add-x", { action: add }), item("a")],
        });

        const row = HtmlLocator.role("button", { name: /Pick up X, drop Y/ });

        yield* play.expect(row).toHaveText(/Streamer.*\+3\.2 fpts/);

        assert.lengthOf(play.root.text().split("Pick up X, drop Y"), 2);

        yield* play.click(row);

        assert.deepStrictEqual(play.root.emitted, [LandingEvents.Picked({ competition: NFL, league: LEAGUE })]);
      }),
    );

    it.effect("shows no add where the league offers none", () =>
      Effect.gen(function* () {
        const { play } = yield* landingWith({});

        assert.notMatch(play.root.text(), /Streamer|Keeper/);
      }),
    );

    it.effect("pins a league from its card", () =>
      Effect.gen(function* () {
        const { play, pinned } = yield* landingWith({});

        yield* play.click(HtmlLocator.role("button", { name: /Pin Work League/ }));

        yield* Effect.promise(() => new Promise((resolve) => setTimeout(resolve, 50)));

        assert.deepStrictEqual(JSON.parse(pinned()), { key: "nfl-sleeper", league_id: "900", pinned: true });
      }),
    );
  });
});

describe("the inbox", () => {
  it.layer(page(), { buildPerTest: true })("across leagues", (it) => {
    it.effect("opens the league an item is from", () =>
      Effect.gen(function* () {
        const { play } = yield* landingWith({ items: [item("a")] });

        yield* play.click(HtmlLocator.role("button", { name: /Start a/ }));

        assert.deepStrictEqual(play.root.emitted, [LandingEvents.Picked({ competition: NFL, league: LEAGUE })]);
      }),
    );

    it.effect("says a deadline every row shares on none of them, and one only some share on each", () =>
      Effect.gen(function* () {
        const due = (key: string, when: string) => item(key, { action: { ...actionOf({ key, title: `Start ${key}` }), when } });
        const shared = yield* landingWith({ items: [due("a", "GW15 deadline"), due("b", "GW15 deadline")] });

        yield* shared.play.expect(HtmlLocator.role("button", { name: /Start b/ })).toExist();

        assert.notInclude(shared.play.root.text(), "GW15 deadline");

        const mixed = yield* landingWith({ items: [due("c", "GW15 deadline"), due("d", "GW16")] });

        yield* mixed.play.expect(HtmlLocator.role("button", { name: /Start c/ })).toHaveText(/GW15 deadline/);
      }),
    );

    it.effect("counts down to the next lock at the top and on its row", () =>
      Effect.gen(function* () {
        const at = new Date(Date.now() + 90 * 60_000 - 30_000).toISOString();
        const locking = item("a", { action: { ...actionOf({ key: "a", title: "Start a" }), when: "Sun", deadline: { at, locks: "kickoff" } } });
        const { play } = yield* landingWith({ items: [locking] });

        yield* play.expect(HtmlLocator.role("button", { name: /Start a/ })).toHaveText(/1h 30m/);

        assert.isTrue(play.root.text().includes("Next lock: Kickoff in 1h 30m"));
      }),
    );

    it.effect("shows a league that failed beside the leagues that came back", () =>
      Effect.gen(function* () {
        const { play } = yield* landingWith({
          items: [item("a")],
          failures: [
            { key: "nfl-sleeper", league_id: "901", league: "Home League", error: { detail: "Sleeper is down.", code: "platform_unavailable", remedy: null } },
          ],
        });

        yield* play.expect(HtmlLocator.role("alert")).toHaveText(/Sleeper is down/);

        const text = play.root.text();

        assert.isTrue(["Start a", "Home League"].every((said) => text.includes(said)));
      }),
    );
  });
});
