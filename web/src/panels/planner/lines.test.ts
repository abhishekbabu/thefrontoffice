import { describe, expect, it } from "vitest";
import { allowanceText, budgetLine, headline, moveText, optionLine, signed } from "@/panels/planner/lines";
import { BEST, PLAN, moveOf, stepOf } from "@/test/plans";

describe("a plan's lines", () => {
  it("leads with what the plan gains over making no move, over its span", () => {
    expect(headline(PLAN)).toBe("+31.6 pts over GW15–18 vs no moves");
    expect(headline({ ...PLAN, best: { gain: 0, steps: [] } })).toBe("No move gains over GW15–18");
  });

  it("signs a gain, a loss and nothing", () => {
    expect([signed(2), signed(-1.25), signed(0)]).toEqual(["+2.0", "−1.3", "0.0"]);
  });

  it("names each period's moves, a free one kept, or nothing", () => {
    expect(BEST.steps.map(moveText)).toEqual(["Wirtz for Cherki", "roll", "—", "Rudoni for Henderson, Saka for Bowen"]);
  });

  it("counts the free moves spent and the hit past them", () => {
    expect(BEST.steps.map(allowanceText)).toEqual(["1 of 1", "1", "2", "2 of 1 · −4"]);
  });

  it("calls moves a boost frees past the free ones free", () => {
    const wildcard = stepOf({ period: 15, boost: "Wildcard", moves: [moveOf("A", "B"), moveOf("C", "D")], rolled: false });

    expect(allowanceText(wildcard)).toBe("free");
  });

  it("puts an option on one line, only the periods that do something", () => {
    expect(optionLine(BEST)).toBe("GW15 Wirtz for Cherki · GW17 Bench Boost · GW18 Rudoni for Henderson, Saka for Bowen");
    expect(optionLine({ gain: 0, steps: [stepOf({ period: 15 })] })).toBe("no moves");
  });

  it("says what there is to spend: the free moves, the bank, then the chips", () => {
    expect(budgetLine(PLAN)).toBe("1 FT, next −4 · £0.8m · Chips: Free Hit, Bench Boost");
  });
});
