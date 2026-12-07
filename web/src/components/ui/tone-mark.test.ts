import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { ToneMark } from "@/components/ui/tone-mark";
import { page, showing } from "@/test/play";

describe("ToneMark", () => {
  it.layer(page(), { buildPerTest: true })("a toned value", (it) => {
    it.effect("marks a good value with a sign beside it and names it in full", () =>
      Effect.gen(function* () {
        const play = yield* HtmlPlay.make(
          showing((h) => ToneMark(h, { value: "BOS", tone: "good", label: "vs BOS, softest of 30" })),
          {},
        );

        yield* play.expect(HtmlLocator.label("vs BOS, softest of 30")).toExist();

        assert.strictEqual(play.root.text(), "BOS+");
      }),
    );

    it.effect("marks a warning with its own sign, or a word where one is given", () =>
      Effect.gen(function* () {
        const signed = yield* HtmlPlay.make(showing((h) => ToneMark(h, { value: "PHX", tone: "warning", label: "PHX" })), {});

        assert.strictEqual(signed.root.text(), "PHX−");

        const worded = yield* HtmlPlay.make(
          showing((h) =>
            ToneMark(h, { value: "4", tone: "warning", label: "difficulty 4, hard", marks: { good: "easy", warning: "hard", neutral: "" } }),
          ),
          {},
        );

        assert.strictEqual(worded.root.text(), "4hard");
      }),
    );

    it.effect("adds no mark to a neutral value", () =>
      Effect.gen(function* () {
        const play = yield* HtmlPlay.make(showing((h) => ToneMark(h, { value: "DEN", tone: "neutral", label: "vs DEN" })), {});

        assert.strictEqual(play.root.text(), "DEN");
      }),
    );
  });
});
