import { describe, expect, it } from "@effect/vitest";
import { strip } from "@/components/league/season/luck";
import { luck, team } from "@/test/season";

describe("the strip", () => {
  it("holds only what the league fills", () => {
    expect(strip(luck(), team()).map((s) => [s.label, s.value])).toEqual([
      ["Record", "2-4"],
      ["All-play", "27-27"],
      ["Luck", "−1.0 W"],
      ["Lineup", "91%"],
    ]);

    expect(strip(luck({ lineup: null }), team({ record: null, luck: null })).map((s) => s.label)).toEqual(["All-play"]);
  });

});
