import { describe, expect, it } from "vitest";
import { answer, filtered, risingFree } from "@/components/league/players/trend-board";
import { share, trendOf } from "@/test/trends";

const BOARD = [
  trendOf("breaking"),
  trendOf("rising", { breakout: false }),
  trendOf("flat", { rising: false, breakout: false, measures: [share("Min", 30, 30, "flat")] }),
  trendOf("mine", { held: "mine" }),
  trendOf("theirs", { held: "rival" }),
];

describe("the trend board", () => {
  it("keeps the wire's rows, your own, or every row", () => {
    expect(filtered(BOARD, "wire").map((t) => t.player_id)).toEqual(["breaking", "rising", "flat"]);
    expect(filtered(BOARD, "mine").map((t) => t.player_id)).toEqual(["mine"]);
    expect(filtered(BOARD, "league")).toHaveLength(5);
  });

  it("counts only the rising roles nobody holds", () => {
    expect(risingFree(BOARD).map((t) => t.player_id)).toEqual(["breaking", "rising"]);
  });

  it("opens on how many rising roles the wire has, and how many break out", () => {
    expect(answer(BOARD)).toBe("2 rising roles on your wire, 1 breaking out");
    expect(answer([trendOf("one", { breakout: false })])).toBe("1 rising role on your wire");
    expect(answer([])).toBe("No rising roles on your wire");
  });
});
