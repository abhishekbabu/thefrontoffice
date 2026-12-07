import { describe, expect, it } from "@effect/vitest";
import { luckValue, rate, record, verdict } from "@/components/league/season/figures";
import { team } from "@/test/season";

describe("the season's figures", () => {
  it("write a record, its rate and luck as a record is quoted", () => {
    expect(record({ wins: 2, losses: 4, ties: 0 })).toBe("2-4");
    expect(record({ wins: 2, losses: 4, ties: 1 })).toBe("2-4-1");
    expect(rate({ wins: 27, losses: 27, ties: 0 })).toBe(".500");
    expect(rate({ wins: 3, losses: 0, ties: 0 })).toBe("1.000");
    expect(rate({ wins: 0, losses: 0, ties: 0 })).toBe("—");
    expect(luckValue(-1)).toBe("−1.0 W");
    expect(luckValue(1.6)).toBe("+1.6 W");
  });

  it("answer with the record beside the all-play rate, or the all-play alone without head-to-heads", () => {
    expect(verdict(team())).toBe("2-4 with a .500 all-play");
    expect(verdict(team({ record: null }))).toBe(".500 all-play (27-27)");
  });

});
