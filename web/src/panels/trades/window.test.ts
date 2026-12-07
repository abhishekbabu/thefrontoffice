import { describe, expect, it } from "@effect/vitest";
import { closedSaid } from "@/panels/trades/window";

describe("a closed window, in one line", () => {
  it("dates a passed deadline", () => {
    expect(closedSaid({ open: false, closed_because: "deadline_passed", deadline: "2026-11-22" })).toContain("22 Nov");
  });

  it("names a regular season played and a season not under way apart", () => {
    const over = closedSaid({ open: false, closed_because: "season_over", deadline: null });
    const none = closedSaid({ open: false, closed_because: "no_season", deadline: null });

    expect(over).not.toBe(none);
  });

  it("says nothing while trades are open", () => {
    expect(closedSaid({ open: true, closed_because: null, deadline: "2027-02-25" })).toBe("");
  });
});
