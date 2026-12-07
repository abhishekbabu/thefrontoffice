import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, expect, it } from "@effect/vitest";
import { Effect } from "effect";
import { figure, placed, RangeMark, RangePair, said } from "@/components/ui/range-mark";
import { page, showing } from "@/test/play";

const boom = { floor: 6, median: 10.9, ceiling: 19 };
const steady = { floor: 7, median: 11.4, ceiling: 13 };

describe("a range's figures", () => {
  it("keeps a decimal under ten, none from ten, and a typographic minus", () => {
    expect([figure(6), figure(10.9), figure(19.04), figure(-1.5), figure(0)]).toEqual(["6", "11", "19", "−1.5", "0"]);
  });

  it("says the range in full for its tooltip", () => {
    expect(said(boom)).toBe("Floor 6 · median 11 · ceiling 19");
  });

  it("places the median along the track, the middle where the range has no width", () => {
    expect(placed({ floor: 0, median: 5, ceiling: 20 })).toBe(0.25);

    expect(placed({ floor: 4, median: 4, ceiling: 4 })).toBe(0.5);
  });
});

it.layer(page(), { buildPerTest: true })("RangeMark", (it) => {
  it.effect("shows the floor and the ceiling either side of the median's mark, named in full", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(showing((h) => RangeMark(h, { key: "r", range: boom })), {});

      assert.match(play.root.text(), /^619Floor 6/);

      yield* play.expect(HtmlLocator.label("Range Floor 6 · median 11 · ceiling 19, the 10th to 90th percentile of his simulated weeks")).toExist();
    }),
  );

  it.effect("sets a start's range before the one it sits", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(
        showing((h) => RangePair(h, { key: "p", ranges: { start: boom, sit: steady, stance: "chase" } })),
        {},
      );

      assert.match(play.root.text(), /^619Floor 6 .*vs713Floor 7/);
    }),
  );
});
