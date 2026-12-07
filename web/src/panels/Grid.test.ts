import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect, Option } from "effect";
import { http, HttpResponse } from "msw";
import { AppRoute } from "@/lib/route";
import type { Slate } from "@/lib/types";
import { GridPanel } from "@/panels/Grid";
import { competitionOf, leagueOf } from "@/test/leagues";
import { page } from "@/test/play";
import { WEEK } from "@/test/slates";
import { server } from "@/test/server";

const AT = "/nba-yahoo/L1/grid";

const LEAGUE = leagueOf("L1");

const DAILY = competitionOf({ key: "nba-yahoo", browses_weeks: true, browses_days: true });

const open = (slate: Slate, at = AT) => {
  server.use(
    http.get("*/week", () => HttpResponse.json({ weeks: { week: 7, current: 7, first: 1, last: 20 } })),
    http.get("*/weeks/:week/games", () => HttpResponse.json(slate)),
  );

  return HtmlPlay.make(GridPanel, { competition: DAILY, league: LEAGUE, route: Option.getOrThrow(AppRoute.parse(at)) });
};

/** Each club's link in the table, top to bottom. */
const CLUBS = HtmlLocator.role("link", { name: / free agents/ });

describe("the schedule grid", () => {
  it.layer(page(AT), { buildPerTest: true })("a daily-lineup week", (it) => {
    it.effect("lists every club, most games that fit your lineup first, each opening its free agents", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.expect(HtmlLocator.role("link", { name: /^DEN free agents/ })).toHaveAttribute("href", "/nba-yahoo/L1/players?club=DEN");

        yield* play.expect(HtmlLocator.role("link", { name: "LAL free agents (2 yours, 1 your opponent's)" })).toExist();

        assert.deepEqual(
          play.root.all(CLUBS).map((link) => link.attrs?.href ?? ""),
          ["DEN", "BOS", "LAL", "MIA", "NYK", "PHX"].map((club) => `/nba-yahoo/L1/players?club=${club}`),
        );
      }),
    );

    it.effect("heads each day with the teams playing it, an off-night said in a word, and both sides' starts", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.expect(Locator.text("Teams")).toExist();

        const text = play.root.text();

        assert.include(text, "2 off");

        assert.include(text, "You9");

        assert.include(text, "Opp8");
      }),
    );

    it.effect("marks a soft or tough defense in a sign as well as colour, and says it in full", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.expect(HtmlLocator.label("vs BOS, softest of 30")).toExist();

        yield* play.expect(HtmlLocator.label("at PHX, toughest of 30")).toExist();
      }),
    );

    it.effect("keeps only the clubs playing on every day checked", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.click(HtmlLocator.role("button", { name: "Plays Tue 1 Dec" }));

        yield* play.expect(HtmlLocator.role("link", { name: /^BOS free agents/ })).toBeAbsent();

        yield* play.expect(Locator.text("2 of 6 teams · 5 days")).toExist();

        assert.lengthOf(play.root.all(CLUBS), 2);
      }),
    );

    it.effect("sorts by a heading clicked", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.click(HtmlLocator.role("button", { name: /Sort by Team/ }));

        yield* play.expect(HtmlLocator.role("button", { name: /Sort by Team, fewest first/ })).toExist();
      }),
    );

    it.effect("counts Fits for the position picked, Any as every open slot", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);
        const first = () => play.root.all(CLUBS).map((link) => link.attrs?.href ?? "").slice(0, 3);

        yield* play.expect(HtmlLocator.role("button", { name: "Any" })).toHaveAttribute("aria-pressed", "true");

        yield* play.click(HtmlLocator.role("button", { name: "C" }));

        yield* play.expect(HtmlLocator.role("button", { name: "C" })).toHaveAttribute("aria-pressed", "true");

        // Only Friday's open slot takes a centre: BOS and DEN play it, LAL does not.
        assert.deepEqual(
          first(),
          ["BOS", "DEN", "LAL"].map((club) => `/nba-yahoo/L1/players?club=${club}`),
        );
      }),
    );

    it.effect("opens on the position the address carries from Free agents", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK, `${AT}?position=PG`);

        yield* play.expect(HtmlLocator.role("button", { name: "PG" })).toHaveAttribute("aria-pressed", "true");
      }),
    );

    it.effect("reads a slot taking several positions, Free agents' G, as each of them", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK, `${AT}?position=G`);

        yield* play.expect(HtmlLocator.role("button", { name: "PG" })).toHaveAttribute("aria-pressed", "true");

        yield* play.expect(HtmlLocator.role("button", { name: "SG" })).toHaveAttribute("aria-pressed", "true");

        yield* play.expect(HtmlLocator.role("button", { name: "Any" })).toHaveAttribute("aria-pressed", "false");
      }),
    );

    it.effect("picks several positions at once, and Any clears them", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.click(HtmlLocator.role("button", { name: "PG" }));

        yield* play.click(HtmlLocator.role("button", { name: "C" }));

        yield* play.expect(HtmlLocator.role("button", { name: "PG" })).toHaveAttribute("aria-pressed", "true");

        yield* play.expect(HtmlLocator.role("button", { name: "C" })).toHaveAttribute("aria-pressed", "true");

        // Against a guard and a centre at once BOS is soft to one and tough to the other: said in full, shaded neither.
        yield* play.expect(HtmlLocator.label("vs BOS, the most to PGs; the fewest to Cs")).toExist();

        yield* play.click(HtmlLocator.role("button", { name: "Any" }));

        yield* play.expect(HtmlLocator.role("button", { name: "C" })).toHaveAttribute("aria-pressed", "false");

        yield* play.expect(HtmlLocator.label("vs BOS, softest of 30")).toExist();
      }),
    );

    it.effect("keeps a day with no games as a column saying so, with no chip to filter by it", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.expect(Locator.text("no games")).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: "Plays Thu 3 Dec" })).toBeAbsent();

        yield* play.expect(HtmlLocator.role("button", { name: /Sort by Thu 3 Dec/ })).toExist();
      }),
    );

    it.effect("says so rather than drawing an empty grid where the slate counts no days", () =>
      Effect.gen(function* () {
        const play = yield* open({ ...WEEK, days: [], clubs: [], positions: [] });

        yield* play.expect(Locator.text("No daily lineups this week")).toExist();
      }),
    );

    it.effect("offers itself beside Free agents and Compare", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.expect(HtmlLocator.role("link", { name: "Schedule grid" })).toExist();

        yield* play.expect(HtmlLocator.role("link", { name: "Compare" })).toExist();
      }),
    );
  });
});
