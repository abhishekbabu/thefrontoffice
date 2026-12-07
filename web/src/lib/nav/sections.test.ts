import { describe, expect, it } from "vitest";
import { carried, LEAGUE_TABS, SECTION, SECTION_OF, SECTIONS } from "./sections";
import { VIEWS } from "@/lib/views";

describe("the sections", () => {
  it("are five, each opening on a page of its own", () => {
    expect(SECTIONS).toHaveLength(5);

    for (const section of SECTIONS) expect(SECTION_OF[SECTION[section].opens]).toBe(section);
  });

  it("put every League tab under League, the table first", () => {
    expect(LEAGUE_TABS.map((tab) => SECTION_OF[tab])).toEqual(LEAGUE_TABS.map(() => "league"));
    expect(SECTION.league.opens).toBe(LEAGUE_TABS[0]);
  });

  it("carry a page to another league, Compare as Players, and fall back to Today where it is not offered", () => {
    expect(carried("schedule", { finds_trades: false, draws_grid: false })).toBe("schedule");
    expect(carried("compare", { finds_trades: false, draws_grid: false })).toBe("players");
    expect(carried("trades", { finds_trades: true, draws_grid: false })).toBe("trades");
    expect(carried("trades", { finds_trades: false, draws_grid: false })).toBe("today");
    expect(carried("grid", { finds_trades: false, draws_grid: true })).toBe("grid");
    expect(carried("grid", { finds_trades: false, draws_grid: false })).toBe("players");
    expect(carried("planner", { finds_trades: false, draws_grid: false, plans_moves: true })).toBe("planner");
    expect(carried("planner", { finds_trades: false, draws_grid: false })).toBe("players");
    expect(carried("trends", { finds_trades: false, draws_grid: false, reads_trends: true })).toBe("trends");
    expect(carried("trends", { finds_trades: false, draws_grid: false })).toBe("players");
    expect(carried("season", { finds_trades: false, draws_grid: false, reads_luck: true })).toBe("season");
    expect(carried("season", { finds_trades: false, draws_grid: false, reads_luck: false })).toBe("today");
  });

  it("list Compare, the schedule grid and the planner under Players, rather than sections of their own", () => {
    expect(SECTION_OF.compare).toBe("players");
    expect(SECTION_OF.grid).toBe("players");
    expect(SECTION_OF.planner).toBe("players");
    expect(SECTION_OF.trends).toBe("players");

    expect(VIEWS.filter((view) => !Object.values(SECTION).some((s) => s.opens === view) && !LEAGUE_TABS.some((t) => t === view))).toEqual([
      "compare",
      "grid",
      "planner",
      "trends",
    ]);
  });
});
