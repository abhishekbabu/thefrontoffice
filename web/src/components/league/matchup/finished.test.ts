import { assert, describe, it } from "@effect/vitest";
import { resultText, type WeekResult } from "@/components/league/matchup/finished";

const result = (extra: Partial<WeekResult> & Pick<WeekResult, "outcome">): WeekResult => ({
  margin: null,
  won: null,
  lost: null,
  tied: null,
  ...extra,
});

describe("a settled week's result", () => {
  it("reads a points week by its margin, whichever side won it", () => {
    assert.strictEqual(resultText(result({ outcome: "won", margin: 12 })), "W by 12");

    assert.strictEqual(resultText(result({ outcome: "lost", margin: -3.5 })), "L by 3.5");

    assert.strictEqual(resultText(result({ outcome: "drawn", margin: 0 })), "T");
  });

  it("reads a categories week by its tally, the level ones only where there are any", () => {
    assert.strictEqual(resultText(result({ outcome: "won", won: 6, lost: 3, tied: 0 })), "W 6-3");

    assert.strictEqual(resultText(result({ outcome: "lost", won: 3, lost: 6, tied: 0 })), "L 3-6");

    assert.strictEqual(resultText(result({ outcome: "won", won: 5, lost: 3, tied: 1 })), "W 5-3-1");
  });
});
