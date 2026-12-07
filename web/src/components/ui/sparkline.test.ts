import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { Sparkline, sparkPoints } from "@/components/ui/sparkline";
import { page, showing } from "@/test/play";

describe("sparkPoints", () => {
  it("runs oldest to newest across the box, the highest at the top", () => {
    assert.strictEqual(sparkPoints([0, 10], 40, 10), "0,8.5 40,1.5");
  });

  it("sits a flat run in the middle", () => {
    assert.strictEqual(sparkPoints([5, 5, 5], 40, 10), "0,5 20,5 40,5");
  });

  it("draws nothing for no figures", () => {
    assert.strictEqual(sparkPoints([]), "");
  });
});

describe("Sparkline", () => {
  it.layer(page(), { buildPerTest: true })("a line", (it) => {
    it.effect("is an image named for what it shows", () =>
      Effect.gen(function* () {
        const play = yield* HtmlPlay.make(showing((h) => h.div.children(Sparkline(h, { values: [20, 31], label: "Minutes by game" }))), {});

        yield* play.expect(HtmlLocator.role("img", { name: "Minutes by game" })).toExist();
      }),
    );

    it.effect("draws nothing through a single figure", () =>
      Effect.gen(function* () {
        const play = yield* HtmlPlay.make(showing((h) => h.div.children(Sparkline(h, { values: [20], label: "One game" }))), {});

        yield* play.expect(HtmlLocator.role("img", { name: "One game" })).toBeAbsent();
      }),
    );
  });
});
