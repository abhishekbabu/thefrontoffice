import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect, Option } from "effect";
import { HttpResponse } from "msw";
import { AppRoute } from "@/lib/route";
import { GridPanel } from "@/panels/Grid";
import type { ScheduleGrid } from "@/panels/grid/counts";
import { competitionOf, leagueOf } from "@/test/leagues";
import { page } from "@/test/play";
import { WEEK, WEEKS } from "@/test/slates";
import { http, server } from "@/test/server";

const AT = "/nba-yahoo/L1/grid";

const LEAGUE = leagueOf("L1");

const DAILY = competitionOf({ key: "nba-yahoo", browses_weeks: true, browses_days: true, draws_grid: true });

const open = (grid: ScheduleGrid, at = AT) => {
  server.use(
    http.get("*/week", () => HttpResponse.json({ weeks: { week: 7, current: 7, first: 1, last: 20 } })),
    http.get("*/schedule", () => HttpResponse.json(grid)),
  );

  return HtmlPlay.make(GridPanel, { competition: DAILY, league: LEAGUE, route: Option.getOrThrow(AppRoute.parse(at)) });
};

/** Each club's link in the table, top to bottom. */
const CLUBS = HtmlLocator.role("link", { name: / free agents/ });

/** The club each link opens, from its address. */
const clubOf = (link: { attrs?: Readonly<Record<string, string | undefined>> | undefined }) =>
  (link.attrs?.["href"] ?? "").replace("/nba-yahoo/L1/players?club=", "");

describe("the schedule grid", () => {
  it.layer(page(AT), { buildPerTest: true })("a daily-lineup week", (it) => {
    it.effect("leads with its answer, then lists every club, most games that fit first, each opening its free agents", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.expect(HtmlLocator.role("link", { name: /^DEN free agents/ })).toExist();

        assert.match(play.root.text(), /Most games that fit your lineup: DEN/);

        yield* play.expect(HtmlLocator.role("link", { name: /^DEN free agents/ })).toHaveAttribute("href", "/nba-yahoo/L1/players?club=DEN");

        yield* play.expect(HtmlLocator.role("link", { name: "LAL free agents (2 yours, 1 your opponent's)" })).toExist();

        assert.deepEqual(play.root.all(CLUBS).map(clubOf), ["DEN", "BOS", "LAL", "MIA", "NYK", "PHX"]);
      }),
    );

    it.effect("heads each period with the clubs playing it and both sides' starts, a day with none saying so", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.expect(Locator.text("Teams")).toExist();

        const text = play.root.text();

        assert.include(text, "2 off");

        assert.include(text, "no games");

        assert.include(text, "You9");

        assert.include(text, "Opp8");

        yield* play.expect(HtmlLocator.role("button", { name: "Plays Thu 3 Dec" })).toBeAbsent();
      }),
    );

    it.effect("keeps only the clubs playing in every period checked", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.click(HtmlLocator.role("button", { name: "Plays Tue 1 Dec" }));

        yield* play.expect(Locator.text("2 of 6 teams · 5 days")).toExist();

        assert.lengthOf(play.root.all(CLUBS), 2);
      }),
    );

    it.effect("shades opponents and counts Fits for the positions picked, several at once, and Any clears them", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.expect(HtmlLocator.label("vs BOS, softest of 30")).toExist();

        yield* play.click(HtmlLocator.role("button", { name: "C" }));

        // Only Friday's open slot takes a centre: BOS and DEN play it, LAL does not.
        assert.deepEqual(play.root.all(CLUBS).map(clubOf).slice(0, 3), ["BOS", "DEN", "LAL"]);

        yield* play.click(HtmlLocator.role("button", { name: "PG" }));

        yield* play.expect(HtmlLocator.label("vs BOS, the most to PGs; the fewest to Cs")).toExist();

        yield* play.click(HtmlLocator.role("button", { name: "Any" }));

        yield* play.expect(HtmlLocator.role("button", { name: "C" })).toHaveAttribute("aria-pressed", "false");
      }),
    );

    it.effect("reads a slot taking several positions, Free agents' G, as each of them", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK, `${AT}?position=G`);

        yield* play.expect(HtmlLocator.role("button", { name: "PG" })).toHaveAttribute("aria-pressed", "true");

        yield* play.expect(HtmlLocator.role("button", { name: "SG" })).toHaveAttribute("aria-pressed", "true");
      }),
    );

    it.effect("sorts by a heading clicked", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.click(HtmlLocator.role("button", { name: /Sort by Team/ }));

        yield* play.expect(HtmlLocator.role("button", { name: /Sort by Team, lowest first/ })).toExist();
      }),
    );

    it.effect("says so rather than drawing an empty grid", () =>
      Effect.gen(function* () {
        const play = yield* open({ ...WEEK, rows: [] });

        yield* play.expect(Locator.text("No schedule to grid this week")).toExist();
      }),
    );

    it.effect("offers itself beside Free agents and Compare", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEK);

        yield* play.expect(HtmlLocator.role("link", { name: "Schedule grid" })).toExist();
      }),
    );
  });

  it.layer(page(AT), { buildPerTest: true })("a league of weeks", (it) => {
    it.effect("numbers each matchup, stars the playoff weeks, names a bye and leads with the easiest run", () =>
      Effect.gen(function* () {
        const play = yield* open(WEEKS);

        yield* play.click(HtmlLocator.role("button", { name: "RB" }));

        yield* play.expect(HtmlLocator.role("button", { name: "RB" })).toHaveAttribute("aria-pressed", "true");

        assert.match(play.root.text(), /Easiest RB run W16–W17: DET/);

        const text = play.root.text();

        assert.include(text, "ATL 3");

        assert.include(text, "W16 ★");

        assert.include(text, "bye");

        assert.notInclude(text, "Fits");
      }),
    );

    it.effect("marks each week's fantasy opponent and the clubs they hold that week", () =>
      Effect.gen(function* () {
        const facing = WEEKS.periods.map((p) => (p.key === "16" ? { ...p, facing: "Rival", against: { DET: 2 } } : p));

        const play = yield* open({ ...WEEKS, periods: facing });

        yield* play.expect(HtmlLocator.label("Rival has 2 here")).toExist();

        assert.include(play.root.text(), "FacingRival");
      }),
    );
  });
});
