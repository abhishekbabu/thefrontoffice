import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, it } from "@effect/vitest";
import { Effect, Schema } from "effect";
import { Select } from "@/components/ui/controls/select";
import { page } from "@/test/play";

const PickerMessage = UiSchema.TaggedEnum({ Picked: { value: Schema.String } });

/** A page holding one `Select` over three teams, remembering the last one picked. */
function picker(empty?: string) {
  return Html.component({ name: "Picker", model: Schema.String, message: PickerMessage }).make({
    init: () => "",
    update: { Picked: (_, { value }) => value },
    view: (h, model) =>
      h.div(
        Select(h, {
          label: "Team",
          value: model,
          choices: [
            { value: "1", label: "cookin curry (you)" },
            { value: "2", label: "Dunk Tank" },
            { value: "3", label: "Bench Mob" },
          ],
          empty,
          onPick: (value) => PickerMessage.Picked({ value }),
        }),
        h.output.children(`picked:${model}`),
      ),
  });
}

const field = HtmlLocator.role("combobox", { name: "Team" });

it.layer(page(), { buildPerTest: true })("a select", (it) => {
  it.effect("is named by its label and lists every choice", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(picker(), {});

      yield* play.expect(field).toExist();

      assert.lengthOf(play.root.all(Locator.inside(field, HtmlLocator.role("option"))), 3);
    }),
  );

  it.effect("sends the value of the choice picked", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(picker(), {});

      yield* play.change(field, "2");

      yield* play.expect(HtmlLocator.role("status")).toHaveText("picked:2");
    }),
  );

  it.effect("leads with an entry carrying no value when given one", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(picker("Nobody"), {});

      const options = play.root.all(Locator.inside(field, HtmlLocator.role("option")));

      assert.lengthOf(options, 4);

      assert.strictEqual(options[0]?.attrs?.value, "");
    }),
  );

  it.effect("draws its own arrow, hidden from a screen reader", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(picker(), {});

      yield* play.expect(Locator.attr("aria-hidden")).toHaveAttribute("aria-hidden", "true");
    }),
  );
});
