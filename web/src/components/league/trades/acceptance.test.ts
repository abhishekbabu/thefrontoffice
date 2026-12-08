import { describe, expect, it } from "@effect/vitest";
import { accepting } from "@/components/league/trades/acceptance";

describe("whether they would take it", () => {
  it("says a long shot in a word, a warning, with every reason on hover", () => {
    const read = accepting({
      likelihood: "long_shot",
      reasons: ["they give a top-10 name for a top-60", "past any trade this league has made"],
      gap: 0.6,
      tolerated: 0.34,
    });

    expect(read.label).toBe("Long shot");

    expect(read.variant).toBe("warn");

    expect(read.why.split(" · ")).toHaveLength(2);
  });

  it("tells likely from maybe in words, not only in tone", () => {
    const likely = accepting({ likelihood: "likely", reasons: [], gap: null, tolerated: null });
    const maybe = accepting({ likelihood: "maybe", reasons: [], gap: null, tolerated: null });

    expect(likely.label).not.toBe(maybe.label);
  });
});
