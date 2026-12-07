import { describe, expect, it } from "vitest";
import { adds, nowLabel } from "@/panels/planner/words";
import { PLAN } from "@/test/plans";

const ADDS = {
  ...PLAN,
  budget: [{ kind: "adds" as const, amount: 2, limit: 4, hit: 0, chip: null, chips: [], label: "2 of 4 adds left", tone: "neutral" as const }],
};

describe("a plan's word for a move", () => {
  it("reads adds off an add limit, transfers otherwise", () => {
    expect([adds(PLAN), adds(ADDS)]).toEqual([false, true]);
  });

  it("names making every move now in that word", () => {
    expect([nowLabel(PLAN), nowLabel(ADDS)]).toEqual(["Transfer now", "Add now"]);
  });
});
