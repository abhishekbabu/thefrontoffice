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

  it("opens on every rising role the wire has, past the rows listed, and how many break out", () => {
    expect(answer({ wire_rising: 23, wire_breakouts: 4 })).toBe("23 rising roles on your wire, 4 breaking out");
    expect(answer({ wire_rising: 1, wire_breakouts: 0 })).toBe("1 rising role on your wire");
    expect(answer({ wire_rising: 0, wire_breakouts: 0 })).toBe("No rising roles on your wire");
  });
});
