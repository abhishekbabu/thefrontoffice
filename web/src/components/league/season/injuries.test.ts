import { describe, expect, it } from "@effect/vitest";
import { injuryLine, outFor, perWeek } from "@/components/league/season/injuries";
import { absence, injuries } from "@/test/season";

describe("what injuries cost", () => {
  it("says what a healthy roster adds a week in the league's unit, and the weeks it turns of those counted", () => {
    expect(injuryLine(injuries())).toBe("Injuries −2.0 cats/wk · flipped 2 of 6 wks");

    expect(perWeek(injuries({ unit: "pts", lost: 14.46 }))).toBe("−14.5 pts/wk");

    expect(perWeek(injuries({ lost: 0 }))).toBe("0.0 cats/wk");

    expect(injuryLine(injuries({ weeks: 1, flipped: [] }))).toContain("0 of 1 wk");
  });

  it("says what each player cost: points where weeks are won on them, else the starts a healthy lineup gave him", () => {
    expect(outFor(absence("Jackson", 17, 15))).toBe("15 starts");

    expect(outFor(absence("Jackson", 1, 1))).toBe("1 start");

    expect(outFor(absence("Jackson", 1, 1, 12.25))).toBe("−12.3 pts");
  });
});
