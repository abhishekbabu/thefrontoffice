import { describe, expect, it } from "vitest";
import { VIEWS, offers } from "./views";

describe("offers", () => {
  it("offers trades only to a competition that finds them, and every other view to all", () => {
    expect(offers({ finds_trades: false, draws_grid: true }, "trades")).toBe(false);
    expect(offers({ finds_trades: true, draws_grid: true }, "trades")).toBe(true);

    for (const view of VIEWS.filter((v) => v !== "trades")) {
      expect(offers({ finds_trades: false, draws_grid: true }, view)).toBe(true);
    }
  });

  it("offers the schedule grid only where the competition draws one", () => {
    expect(offers({ finds_trades: true, draws_grid: false }, "grid")).toBe(false);
    expect(offers({ finds_trades: true, draws_grid: true }, "grid")).toBe(true);
  });
});
