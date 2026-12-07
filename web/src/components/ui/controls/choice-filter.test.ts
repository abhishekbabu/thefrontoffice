import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, it } from "@effect/vitest";
import { Effect, Schema } from "effect";
import { ChoiceFilter } from "@/components/ui/controls/choice-filter";
import { page } from "@/test/play";

const NeedsMessage = UiSchema.TaggedEnum({ Toggled: { need: Schema.String }, Picked: { need: Schema.String } });

/** A filter over two needs, AST chosen. */
const Needs = Html.component({ name: "Needs", model: Schema.String, message: NeedsMessage }).make({
  init: () => "AST",
  update: { Toggled: (_, { need }) => need, Picked: (_, { need }) => need },
  view: (h, model) =>
    h.div(
      ChoiceFilter(h, {
        label: "Need",
        group: "needs",
        choices: ["AST", "FG%"],
        current: model,
        onToggle: (need) => NeedsMessage.Toggled({ need }),
        onPick: (need) => NeedsMessage.Picked({ need }),
        anyLabel: "Any need",
      }),
    ),
});

it.layer(page(), { buildPerTest: true })("ChoiceFilter", (it) => {
  it.effect("offers each choice as a chip and, for a phone, as a list that says none first", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(Needs, {});

      const chips = play.root.all(Locator.attr("aria-pressed")).map((chip) => [Locator.textOf(chip), chip.attrs?.["aria-pressed"]]);

      assert.deepStrictEqual(chips, [
        ["AST", "true"],
        ["FG%", "false"],
      ]);

      const options = play.root.all(Locator.tag("option")).map((option) => Locator.textOf(option));

      assert.deepStrictEqual(options, ["Any need", "Need AST", "Need FG%"]);
    }),
  );
});
