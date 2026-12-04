import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect, Schema } from "effect";
import { SlideOver, SlideOverHeader } from "@/components/ui/overlays/dialog";
import { page } from "@/test/play";

const PageMessage = UiSchema.TaggedEnum({ ClickedOpen: {}, RequestedClose: {} });

/** `Closed`: the panel asked to close, once per ask. */
const PageEvents = UiSchema.TaggedEnum({ Closed: {} });

/** A page with one button that opens the panel, as a row opens a player. */
const Page = Html.component({
  name: "Page",
  model: Schema.Struct({ open: Schema.Boolean }),
  message: PageMessage,
  events: PageEvents,
}).make({
  init: () => ({ open: false }),
  update: {
    ClickedOpen: ($) => $.evolve({ open: true }),
    RequestedClose: ($) => $.evolve({ open: false }).emit(PageEvents.Closed()),
  },
  view: (h, model) =>
    h.div.attr("data-page", "reading").children(
      h.button.attr("type", "button").on("click", PageMessage.ClickedOpen()).children("Open"),
      SlideOver(h, {
        key: "panel",
        open: model.open,
        label: "Josh Allen",
        onClose: PageMessage.RequestedClose(),
        children: [
          SlideOverHeader(h, { title: ["Josh Allen"], onClose: PageMessage.RequestedClose() }),
          h.button.attr("type", "button").children("First"),
          h.button.attr("type", "button").children("Last"),
        ],
      }),
    ),
});

const dialog = HtmlLocator.role("dialog", { name: "Josh Allen" });

describe("a slide-over", () => {
  it.layer(page(), { buildPerTest: true })("on the page", (it) => {
    const opened = Effect.gen(function* () {
      const play = yield* HtmlPlay.make(Page, {});

      yield* play.click(HtmlLocator.role("button", { name: "Open" }));

      return play;
    });

    it.effect("is announced as a dialog, named for what it is about", () =>
      Effect.gen(function* () {
        const play = yield* opened;

        const { tag, attrs } = play.root.get(dialog);

        // The kit's own: a modal popup says so, so the page behind is not read with it.
        assert.deepStrictEqual([tag, attrs?.["role"], attrs?.["aria-modal"], attrs?.["aria-label"]], [
          "div",
          "dialog",
          "true",
          "Josh Allen",
        ]);
      }),
    );

    it.effect("sits in the browser's top layer, so no page width cap or transform can reach it", () =>
      Effect.gen(function* () {
        const play = yield* opened;

        assert.strictEqual(HtmlLocator.popoverState(play.root.get(Locator.attr("data-dialog-portal"))), "open");
      }),
    );

    it.effect("closes from its header's close button", () =>
      Effect.gen(function* () {
        const play = yield* opened;

        yield* play.click(HtmlLocator.role("button", { name: "Close" }));

        assert.deepStrictEqual(play.root.emitted, [PageEvents.Closed()]);

        yield* play.expect(dialog).toBeAbsent();
      }),
    );
  });
});

/*
 * Focus moving in, Tab kept inside, Escape, focus handed back and the page
 * behind made inert are the kit's DOM listeners on the browser's own top
 * layer: `web/browser/drawer.spec.ts` checks them in Chromium.
 */
