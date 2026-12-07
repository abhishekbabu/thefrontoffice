import { HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import type { Match } from "@/lib/types";
import { DayGrid, days } from "@/panels/fixtures/days";
import { page, showing } from "@/test/play";

const player = (id: string) => ({ player_id: id, name: id, detail: "" });

const game = (label: string, yours: string[], theirs: string[] = []): Match => ({
  label,
  home: "BOS",
  away: "NYK",
  detail: "",
  tone: "neutral",
  home_score: null,
  away_score: null,
  kickoff: null,
  yours: yours.map(player),
  theirs: theirs.map(player),
});

describe("days", () => {
  it("counts each side's players once a day, in the week's order", () => {
    const week = days([
      game("Mon 1 Dec", ["a", "b"], ["x"]),
      game("Mon 1 Dec", ["c"], ["y", "z"]),
      game("Tue 2 Dec", ["a"]),
    ]);

    assert.deepEqual(
      week.map((d) => [d.label, d.yours, d.theirs]),
      [
        ["Mon 1 Dec", 3, 3],
        ["Tue 2 Dec", 1, 0],
      ],
    );
  });

  it("calls a day heavy or light against your usual day that week", () => {
    const week = days([
      game("Mon 1 Dec", ["a", "b", "c", "d"]),
      game("Tue 2 Dec", ["a", "b"]),
      game("Wed 3 Dec", ["a", "b", "c"]),
      game("Thu 4 Dec", ["a"]),
    ]);

    // The usual day is 2.5 players.
    assert.deepEqual(
      week.map((d) => d.load),
      ["heavy", "", "", "light"],
    );
  });

  it("calls nothing heavy or light in a week you have nobody playing", () => {
    assert.deepEqual(
      days([game("Mon 1 Dec", [], ["x"])]).map((d) => d.load),
      [""],
    );
  });
});

describe("DayGrid", () => {
  it.layer(page(), { buildPerTest: true })("the grid", (it) => {
    it.effect("says each day's count for both sides, the lead signed, and a heavy day in a word", () =>
      Effect.gen(function* () {
        const play = yield* HtmlPlay.make(
          showing((h) =>
            DayGrid(h, {
              games: [game("Mon 1 Dec", ["a", "b", "c"], ["x"]), game("Tue 2 Dec", [], ["x", "y"])],
            }),
          ),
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
