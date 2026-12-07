import { describe, expect, it } from "@effect/vitest";
import type { TeamNeeds } from "@/components/league/rosters/needs";
import { FIT_MOST, fitOf, ranked } from "@/panels/trades/needs-map";

const need = (team_id: string, weak: string[], spare: string[], is_mine = false): TeamNeeds => ({
  team_id,
  fewer_wins: [],
  team: team_id.toUpperCase(),
  is_mine,
  format: "categories",
  weak,
  spare,
  crunch: [],
});

const MINE = need("me", ["AST", "FG%", "ST"], ["REB", "BLK"], true);

describe("how a team fits you", () => {
  it("counts its spares you are short of and its shortfalls you can spare", () => {
    expect(fitOf(need("a", ["BLK", "PTS"], ["AST", "ST"]), MINE)).toEqual({
      gives: ["AST", "ST"],
      takes: ["BLK"],
      fit: 3,
    });
  });

  it("counts to a ceiling", () => {
    expect(fitOf(need("a", ["REB", "BLK"], ["AST", "FG%", "ST"]), MINE).fit).toBe(FIT_MOST);
  });

  it("is nothing without your own needs read", () => {
    expect(fitOf(need("a", ["BLK"], ["AST"]), undefined).fit).toBe(0);
  });
});

describe("the map", () => {
  it("ranks every other team best fit first, leaving yours out", () => {
    const order = ranked([MINE, need("poor", ["PTS"], ["3PTM"]), need("good", ["BLK"], ["AST"])]).map((r) => r.team.team_id);

    expect(order).toEqual(["good", "poor"]);
  });
});
