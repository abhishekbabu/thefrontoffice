import { describe, expect, it } from "@effect/vitest";
import { turned } from "@/components/league/season/costs";

describe("a week lineups cost", () => {
  it("says the result it would have turned to, and nothing where it would not have turned", () => {
    expect(turned({ week: 5, was: "loss", could: "win", categories: ["PTS"], inferred: false })).toBe("L → W");

    expect(turned({ week: 2, was: "loss", could: "loss", categories: ["AST"], inferred: false })).toBe("");
  });
});
