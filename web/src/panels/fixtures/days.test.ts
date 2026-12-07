import { HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import type { Slate } from "@/lib/types";
import { DayGrid, days } from "@/panels/fixtures/days";
import { page, showing } from "@/test/play";

const day = (label: string, yours: number, theirs = 0): Slate["days"][number] => ({ label, day: "2026-12-01", games: 1, yours, theirs, open: 0, fits: [] });

describe("days", () => {
  it("keeps the server's counts and order", () => {
    const week = days([day("Mon 1 Dec", 3, 3), day("Tue 2 Dec", 1)]);

    assert.deepEqual(
      week.map((d) => [d.label, d.yours, d.theirs]),
      [
        ["Mon 1 Dec", 3, 3],
        ["Tue 2 Dec", 1, 0],
      ],
    );
  });

  it("calls a day heavy or light against your usual day that week", () => {
    const week = days([day("Mon 1 Dec", 4), day("Tue 2 Dec", 2), day("Wed 3 Dec", 3), day("Thu 4 Dec", 1)]);

    // The usual day is 2.5 starts.
    assert.deepEqual(
      week.map((d) => d.load),
      ["heavy", "", "", "light"],
    );
  });

  it("reads load from your starts alone, not your opponent's", () => {
    assert.deepEqual(
      days([day("Mon 1 Dec", 2, 9), day("Tue 2 Dec", 2, 0)]).map((d) => d.load),
      ["", ""],
    );
  });

  it("calls nothing heavy or light in a week you have nobody to start", () => {
    assert.deepEqual(
      days([day("Mon 1 Dec", 0, 1)]).map((d) => d.load),
      [""],
    );
  });
});

describe("DayGrid", () => {
  it.layer(page(), { buildPerTest: true })("the grid", (it) => {
    it.effect("says each day's count for both sides, the lead signed, and a heavy day in a word", () =>
      Effect.gen(function* () {
        const play = yield* HtmlPlay.make(
          showing((h) => DayGrid(h, { lineup: [day("Mon 1 Dec", 3, 1), day("Tue 2 Dec", 0, 2)] })),
          {},
        );

        const text = play.root.text();

        assert.match(text, /You30/);

        assert.match(text, /Opp12/);

        assert.match(text, /±\+2−2/);

        assert.include(text, "heavy");
      }),
    );
  });
});
