import { describe, expect, it } from "vitest";
import { VIEWS, offers } from "./views";

describe("offers", () => {
  it("offers trades only to a competition that finds them, and every other view to all", () => {
    expect(offers({ finds_trades: false, browses_days: true }, "trades")).toBe(false);
    expect(offers({ finds_trades: true, browses_days: true }, "trades")).toBe(true);

    for (const view of VIEWS.filter((v) => v !== "trades")) {
      expect(offers({ finds_trades: false, browses_days: true }, view)).toBe(true);
    }
  });

  it("offers the schedule grid only where lineups are set a day at a time", () => {
    expect(offers({ finds_trades: true, browses_days: false }, "grid")).toBe(false);
    expect(offers({ finds_trades: true, browses_days: true }, "grid")).toBe(true);
  });
});
