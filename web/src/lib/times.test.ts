import { describe, expect, it } from "vitest";
import { ago, clock, kickoff, moment, shortDate, startsAt } from "@/lib/times";

describe("the day an instant falls on", () => {
  const at = new Date(2026, 11, 14, 15, 0).toISOString();

  it("writes it day first, as the server writes a day, whatever the browser's locale orders", () => {
    expect(shortDate(at)).toBe("14 Dec");
    expect(shortDate(at, "weekday")).toBe("Mon");
    expect(kickoff(at)).toMatch(/^Mon 14 Dec, /);
    expect(startsAt(at, new Date(2026, 11, 1, 12, 0))).toMatch(/^Mon 14 Dec /);
  });

  it("says a moment's time the way a start time says it", () => {
    expect(moment(at, new Date(2026, 11, 14, 18, 0))).toBe(clock(at));
  });
});

describe("how long ago", () => {
  const now = new Date(2026, 11, 4, 12, 0);
  const before = (minutes: number) => new Date(now.getTime() - minutes * 60_000).toISOString();

  it("counts in the largest whole unit", () => {
    expect([before(0), before(12), before(185), before(60 * 24 * 4 + 5)].map((iso) => ago(iso, now))).toEqual([
      "just now",
      "12m ago",
      "3h ago",
      "4d ago",
    ]);
  });
});

describe("a recent moment", () => {
  it("names the day of a moment only when it was not today", () => {
    const now = new Date(2026, 9, 22, 21, 30);

    expect(moment(new Date(2026, 9, 22, 14, 5).toISOString(), now)).not.toMatch(/[A-Za-z]{3}/);
    expect(moment(new Date(2026, 9, 20, 14, 5).toISOString(), now)).toMatch(/^[A-Za-z]{3}/);
  });
});

describe("when a game starts, on a lineup row", () => {
  const now = new Date(2026, 10, 19, 12, 0);

  it("says today for a game today, and the weekday for one later in the week", () => {
    expect(startsAt(new Date(2026, 10, 19, 17, 15).toISOString(), now)).toMatch(/^today /);
    expect(startsAt(new Date(2026, 10, 22, 13, 0).toISOString(), now)).toMatch(/^Sun /);
  });

  it("dates a game more than a week off, where the weekday alone would not place it", () => {
    expect(startsAt(new Date(2026, 11, 6, 15, 0).toISOString(), now)).toMatch(/^Sun.*6/);
    expect(startsAt(new Date(2026, 10, 22, 13, 0).toISOString(), now)).not.toMatch(/22/);
  });
});
