import { describe, expect, it } from "@effect/vitest";
import { needsBrief, needsSaid, type TeamNeeds } from "@/components/league/rosters/needs";

const needs = (over: Partial<TeamNeeds> = {}): TeamNeeds => ({
  team_id: "2",
  team: "Rival",
  is_mine: false,
  format: "categories",
  weak: [],
  spare: [],
  crunch: [],
  ...over,
});

describe("a team's needs", () => {
  it("names what it is short of, what it can spare, and who comes back to no room", () => {
    const said = needsSaid(
      needs({
        weak: ["FT%", "AST"],
        spare: ["REB"],
        crunch: [{ player_id: "k", name: "Kawhi Leonard", detail: "back ~12 Dec" }],
      }),
    );

    expect(said).toContain("FT%, AST");

    expect(said).toContain("REB");

    expect(said).toContain("Kawhi Leonard back ~12 Dec");
  });

  it("says nothing of a team that needs nothing", () => {
    expect(needsSaid(needs())).toBe("");

    expect(needsBrief(needs())).toBe("");
  });

  it("names two margins a side in a cell, marks the rest held back, and counts who comes back to no room", () => {
    const brief = needsBrief(
      needs({
        weak: ["FT%", "AST", "TO"],
        spare: ["REB"],
        crunch: [{ player_id: "k", name: "Kawhi Leonard", detail: "back ~12 Dec" }],
      }),
    );

    expect(brief).toContain("FT%, AST…");

    expect(brief).not.toContain("TO");

    expect(brief).toContain("1 no room");

    expect(brief).not.toContain("Kawhi");
  });
});
