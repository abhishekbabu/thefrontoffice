import { describe, expect, it } from "vitest";
import { VIEWS, offers } from "./views";

describe("offers", () => {
  it("offers trades only to a competition that finds them, and every other view to all", () => {
    expect(offers({ finds_trades: false, draws_grid: true, forecasts: false }, "trades")).toBe(false);
    expect(offers({ finds_trades: true, draws_grid: true, forecasts: false }, "trades")).toBe(true);

    for (const view of VIEWS.filter((v) => v !== "trades" && v !== "planner" && v !== "accuracy")) {
      expect(offers({ finds_trades: false, draws_grid: true }, view)).toBe(true);
    }
  });

  it("offers the accuracy page only where weeks are forecast", () => {
    expect(offers({ finds_trades: true, draws_grid: true, forecasts: false }, "accuracy")).toBe(false);
    expect(offers({ finds_trades: true, draws_grid: true, forecasts: true }, "accuracy")).toBe(true);
  });

  it("offers the schedule grid only where the competition draws one", () => {
    expect(offers({ finds_trades: true, draws_grid: false, forecasts: false }, "grid")).toBe(false);
    expect(offers({ finds_trades: true, draws_grid: true, forecasts: false }, "grid")).toBe(true);
  });

  it("offers the planner only where moves are planned over periods", () => {
    expect(offers({ finds_trades: false, draws_grid: false }, "planner")).toBe(false);
    expect(offers({ finds_trades: false, draws_grid: false, plans_moves: true }, "planner")).toBe(true);
  });
});
