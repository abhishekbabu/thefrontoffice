import { describe, expect, it } from "vitest";
import { adds, expectedHead, nowLabel } from "@/panels/planner/words";
import { PLAN } from "@/test/plans";

const ADDS = {
  ...PLAN,
  allowance: { kind: "adds" as const, amount: 2, limit: 4, hit: 0, chip: null, chips: [], label: "2 of 4 adds left", tone: "neutral" as const },
  unit: "value",
};

describe("a plan's word for a move", () => {
  it("reads adds off an add limit, transfers otherwise", () => {
    expect([adds(PLAN), adds(ADDS)]).toEqual([false, true]);
  });

  it("heads the expected column in the plan's unit", () => {
    expect([expectedHead(PLAN), expectedHead(ADDS)]).toEqual(["xPts", "Value"]);
  });

  it("names making every move now in that word", () => {
    expect([nowLabel(PLAN), nowLabel(ADDS)]).toEqual(["Transfer now", "Add now"]);
  });
});
