import { describe, expect, it } from "vitest";
import { lockLabel } from "@/lib/locks";

describe("when a to-do item locks", () => {
  const now = Date.UTC(2026, 11, 6, 15, 0);
  const at = (minutes: number) => ({ at: new Date(now + minutes * 60_000).toISOString(), locks: "kickoff" });

  it("counts down to a near lock in hours and minutes, naming what locks", () => {
    expect(lockLabel(at(135), "Sun", now)).toMatch(/^Kickoff .*2h 15m$/);
    expect(lockLabel(at(45), "Sun", now)).toMatch(/ 45m$/);
    expect(lockLabel(at(120), "Sun", now)).toMatch(/ 2h$/);
  });

  it("keeps the item's own label for a lock a day or more off, or one not known to the minute", () => {
    expect(lockLabel(at(25 * 60), "before kickoff, Mon 7 Dec", now)).toBe("before kickoff, Mon 7 Dec");
    expect(lockLabel(null, "week 9", now)).toBe("week 9");
  });

  it("says a lock that has passed in words, not as a countdown", () => {
    const passed = lockLabel(at(-5), "Sun", now);

    expect(passed).toMatch(/lock/i);
    expect(passed).not.toMatch(/\d/);
  });
});
