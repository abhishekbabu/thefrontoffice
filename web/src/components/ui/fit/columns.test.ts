import { describe, expect, it } from "@effect/vitest";
import { FLOORS, foldable, planColumns, type Measured } from "@/components/ui/fit/columns";

/** A column of figures or chips: never narrower than it measured. */
const fixed = (width: number, priority: number | null = null, head = width): Measured => ({ width, head, shrinkable: false, floor: width, priority });

/** A column of words that can give way down to its floor. */
const words = (width: number, floor: number = FLOORS.text): Measured => ({ width, head: width, shrinkable: true, floor, priority: null });

const sum = (widths: number[]) => widths.reduce((a, b) => a + b, 0);

describe("fitting a table to its card", () => {
  it("leaves columns that fit as they measured", () => {
    expect(planColumns([words(200), fixed(60), fixed(80)], 400)).toEqual({ widths: [200, 60, 80], folded: [], scrolls: false });
  });

  it("narrows only words, never a figure or a chip, each by its share of what it can give", () => {
    const plan = planColumns([words(240, 144), fixed(60), words(188, 88), fixed(90)], 478);

    expect(plan.scrolls).toBe(false);

    expect(sum(plan.widths)).toBeCloseTo(478);

    expect([plan.widths[1], plan.widths[3]]).toEqual([60, 90]);

    // 100 to give: 96 from the name and 100 from the reading, in that proportion.
    expect(plan.widths[0]).toBeCloseTo(240 - (96 / 196) * 100);

    expect(plan.widths[2]).toBeCloseTo(188 - (100 / 196) * 100);
  });

  it("folds the lowest priority first, and only as many as it takes", () => {
    const plan = planColumns([words(150, 144), fixed(60, 2), fixed(70, 1), fixed(80)], 300);

    expect(plan.folded).toEqual([2]);

    expect(plan.widths[2]).toBe(0);

    expect(plan.scrolls).toBe(false);
  });

  it("gives the room left first to the headings it would cut, and cuts them only as far as room runs short", () => {
    // 60 to spare: "G left" wants 20 more, "Playoffs" 30.
    expect(planColumns([words(300, 144), fixed(30, null, 50), fixed(40, null, 70), fixed(100)], 530).widths).toEqual([300, 50, 70, 100]);

    // 25 short of every heading whole: the name's words give it, rather than a heading.
    expect(planColumns([words(300, 144), fixed(30, null, 50), fixed(40, null, 70), fixed(100)], 495).widths).toEqual([275, 50, 70, 100]);

    // Words at their floor with 25 to spare: each heading gets half of what it asks.
    expect(planColumns([words(150, 144), fixed(30, null, 50), fixed(40, null, 70), fixed(100)], 345).widths).toEqual([150, 40, 55, 100]);
  });

  it("scrolls at the floors once nothing is left to fold", () => {
    const plan = planColumns([words(300, 144), fixed(400)], 300);

    expect(plan).toEqual({ widths: [144, 400], folded: [], scrolls: true });
  });

  it("shows a folding column's cells as table cells until a plan folds them", () => {
    expect(foldable(3)).toEqual({ display: "var(--fold-3, table-cell)" });
  });
});
