import { HtmlPlay } from "@effect/ui/html/testing";
import { assert, it } from "@effect/vitest";
import { Effect } from "effect";
import { Row } from "@/components/league/action-row";
import { Budget, type MoveBudget } from "@/components/league/moves/budget";
import { page, showing } from "@/test/play";

const adds: MoveBudget = { kind: "adds", amount: 0, limit: 3, hit: 0, chip: null, chips: [], label: "0 of 3 adds left", tone: "warning" };
const order: MoveBudget = { kind: "priority", amount: 4, limit: null, hit: 0, chip: null, chips: [], label: "Waiver #4", tone: "neutral" };

it.layer(page(), { buildPerTest: true })("the moves left", (it) => {
  it.effect("says each ration the league puts on moves", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(
        showing((h) => h.div(Budget(h, { budget: [adds, order] }))),
        {},
      );

      // Set apart, not run together as "0 of 3 adds leftWaiver #4".
      assert.strictEqual(play.root.text(), "0 of 3 adds left·Waiver #4");
    }),
  );

  it.effect("shows nothing where the league rations nothing", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(
        showing((h) => h.div(Budget(h, { budget: [] }))),
        {},
      );

      assert.strictEqual(play.root.text(), "");
    }),
  );

  it.effect("sits in a pickup's corner beside what he is added for", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(
        showing((h) =>
          h.ol(
            Row(h, {
              key: "add",
              badge: { label: "Soon", variant: "warn" },
              title: "Add X, drop Y",
              reason: "",
              when: "",
              pickup: "streamer",
              budget: [adds],
            }),
          ),
        ),
        {},
      );

      assert.include(play.root.text(), "Streamer");

      assert.include(play.root.text(), "0 of 3 adds left");
    }),
  );
});
