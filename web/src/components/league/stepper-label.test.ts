import { describe, expect, it } from "vitest";
import { shortWord } from "@/components/league/stepper-label";

describe("a round's short word", () => {
  it("is Wk for a week, and a compound's initials for a gameweek", () => {
    expect(shortWord("week")).toBe("Wk");
    expect(shortWord("gameweek")).toBe("GW");
  });
});
