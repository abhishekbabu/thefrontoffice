import { describe, expect, it } from "@effect/vitest";
import { amount, when } from "@/components/league/season/benched";
import { bench } from "@/test/season";

describe("the bench", () => {
  it("says what the bench held in the league's unit, and when", () => {
    expect(amount(2, "starts")).toBe("2 starts");
    expect(amount(1, "starts")).toBe("1 start");
    expect(amount(18.25, "pts")).toBe("18.3 pts");
    expect(when(bench(5, "A", 2, 2))).toBe("Wk 5 · 2 nights");
    expect(when(bench(5, "A", 1))).toBe("Wk 5");
    expect(when(bench(3, "A", 1, 1, "2026-11-03"))).toMatch(/^Wk 3 · \S+$/);

    expect(when(bench(12, "A", 7, 1, null, true))).toBe("Wk 12 · captain");
    expect(when(bench(4, "A", 9, 1, null, false, true))).toBe("Wk 4 · est.");
  });
});
