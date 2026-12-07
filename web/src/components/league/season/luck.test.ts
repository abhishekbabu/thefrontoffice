import { describe, expect, it } from "@effect/vitest";
import { strip } from "@/components/league/season/luck";
import { luck, team } from "@/test/season";

describe("the strip", () => {
  it("holds only what the league fills", () => {
    expect(strip(luck(), team()).map((s) => [s.label, s.value])).toEqual([
      ["Record", "2-4"],
      ["All-play", "27-27"],
      ["Luck", "−1.0 W"],
      ["Lineup", "90%"],
    ]);

    expect(strip(luck({ lineup: null }), team({ record: null, luck: null })).map((s) => s.label)).toEqual(["All-play"]);
  });

  it("never rounds a lineup short of the best up to all of it", () => {
    const lineup = { unit: "starts" as const, scored: 231, best: 232, share: 0.9957, categories: null };

    expect(strip(luck({ lineup }), team()).find((s) => s.label === "Lineup")?.value).toBe("99%");
  });
});
