import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { PlayersModes } from "@/components/league/players/modes";
import { page, showing } from "@/test/play";

const modes = ({ grid = false, planner = false, trends = false, position }: { grid?: boolean; planner?: boolean; trends?: boolean; position?: string }) =>
  HtmlPlay.make(
    showing((h) =>
      PlayersModes(h, {
        competition: { key: "nba-yahoo", finds_trades: false, draws_grid: grid, plans_moves: planner, reads_trends: trends },
        league: "L1",
        current: "players",
        position,
      }),
    ),
    {},
  );

describe("PlayersModes", () => {
  it.layer(page(), { buildPerTest: true })("the links", (it) => {
    it.effect("offers the schedule grid only where asked, carrying the position filtered to", () =>
      Effect.gen(function* () {
        const play = yield* modes({ grid: true, position: "C" });

        yield* play.expect(HtmlLocator.role("link", { name: "Schedule grid" })).toHaveAttribute("href", "/nba-yahoo/L1/grid?position=C");

        yield* play.expect(HtmlLocator.role("link", { name: "Compare" })).toHaveAttribute("href", "/nba-yahoo/L1/compare");
      }),
    );

    it.effect("leaves the grid out where lineups are not set by the day", () =>
      Effect.gen(function* () {
        const play = yield* modes({});

        yield* play.expect(HtmlLocator.role("link", { name: "Schedule grid" })).toBeAbsent();

        yield* play.expect(HtmlLocator.role("link", { name: "Planner" })).toBeAbsent();
      }),
    );

    it.effect("offers trends only where players' shares of the game are read", () =>
      Effect.gen(function* () {
        const offered = yield* modes({ trends: true });

        yield* offered.expect(HtmlLocator.role("link", { name: "Trends" })).toHaveAttribute("href", "/nba-yahoo/L1/trends");

        const not = yield* modes({});

        yield* not.expect(HtmlLocator.role("link", { name: "Trends" })).toBeAbsent();
      }),
    );

    it.effect("offers the planner only where asked", () =>
      Effect.gen(function* () {
        const play = yield* modes({ planner: true });

        yield* play.expect(HtmlLocator.role("link", { name: "Planner" })).toHaveAttribute("href", "/nba-yahoo/L1/planner");
      }),
    );
  });
});
