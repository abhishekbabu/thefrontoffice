import { HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { DataTable, sortLabel } from "@/components/ui/data-table";
import { page, showing } from "@/test/play";

describe("sortLabel", () => {
  it("says the next click's order by the column's whole name: highest first, then lowest, then cleared", () => {
    assert.strictEqual(sortLabel("Fits", null), "Sort by Fits, highest first");

    assert.strictEqual(sortLabel("Fits", { column: "Fits", descending: true }), "Sort by Fits, lowest first");

    assert.strictEqual(sortLabel("Fits", { column: "Fits", descending: false }), "Clear sorting by Fits");

    assert.strictEqual(sortLabel("Fits", { column: "Games", descending: true }), "Sort by Fits, highest first");
  });

  it("says first what a column measures, where a hint does", () => {
    assert.strictEqual(
      sortLabel("B2B", null, { B2B: "Games the night after another" }),
      "Games the night after another. Sort by B2B, highest first",
    );
  });
});

it.layer(page(), { buildPerTest: true })("DataTable", (it) => {
  it.effect("says what a column measures on a heading that does not sort, reachable by keyboard", () =>
    Effect.gen(function* () {
      const rows = [{ player_id: "1", columns: { Player: "Lopez", Rost: "44%" } }];

      const play = yield* HtmlPlay.make(
        showing((h) => DataTable(h, { rows, hints: { Rost: "% rostered across Yahoo leagues" } })),
        {},
      );

      // A heading is reachable when it holds a control: the hint's button.
      const focusable = play.root
        .all(Locator.tag("th"))
        .map((th) => Locator.query(th, Locator.tag("button")))
        .map((button) => button && Locator.textOf(button));

      assert.deepStrictEqual(focusable, [undefined, "Rost"]);
    }),
  );
});
