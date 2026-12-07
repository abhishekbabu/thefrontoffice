import { assert, describe, it } from "@effect/vitest";
import { gridOf } from "@/panels/grid/counts";
import { playingOn, sorted, takeaway } from "@/panels/grid/order";
import { WEEK, WEEKS } from "@/test/slates";

const { days, rows } = gridOf(WEEK, []);

const clubs = (found: readonly { club: string }[]) => found.map((r) => r.club);

describe("sorted", () => {
  it("defaults to the most games that fit your lineup, then the most games, then by name", () => {
    // DEN fits 2; BOS and LAL fit 1 in 3 games each; MIA and NYK fit none in 2; PHX none in 1.
    assert.deepEqual(clubs(sorted(rows, null, days)), ["DEN", "BOS", "LAL", "MIA", "NYK", "PHX"]);
  });

  it("orders by a figure the league sends, by games, or by name", () => {
    assert.deepEqual(clubs(sorted(rows, { column: "B2B", descending: true }, days)).slice(0, 2), ["LAL", "DEN"]);

    assert.deepEqual(clubs(sorted(rows, { column: "Games", descending: false }, days))[0], "PHX");

    assert.deepEqual(clubs(sorted(rows, { column: "Team", descending: true }, days))[0], "PHX");
  });

  it("puts the clubs playing a period first when its column is clicked", () => {
    assert.deepEqual(clubs(sorted(rows, { column: "2026-12-04", descending: true }, days)).slice(0, 2), ["DEN", "BOS"]);
  });
});

describe("playingOn", () => {
  it("keeps the clubs playing in every period checked, and everyone with none or one the grid lacks", () => {
    assert.deepEqual(clubs(playingOn(rows, ["2026-12-01"], days)), ["DEN", "LAL"]);

    assert.deepEqual(clubs(playingOn(rows, ["2026-11-30", "2026-12-01"], days)), ["LAL"]);

    assert.lengthOf(playingOn(rows, ["1999-01-01"], days), rows.length);
  });
});

describe("takeaway", () => {
  it("names the clubs with the most games that fit where the league counts open slots", () => {
    assert.include(takeaway(WEEK, rows, []), "DEN");

    assert.notInclude(takeaway(WEEK, rows, []), "BOS");
  });

  it("names the easiest run through the marked periods against the positions picked", () => {
    const weeks = gridOf(WEEKS, ["RB"]).rows;

    // W16-W17 against RBs: DET faces the 5th-softest (then a bye); DEN the 27th and 16th.
    const said = takeaway(WEEKS, weeks, ["RB"]);

    assert.match(said, /W16–W17: DET\b/);

    assert.notInclude(said, "DEN");
  });
});
