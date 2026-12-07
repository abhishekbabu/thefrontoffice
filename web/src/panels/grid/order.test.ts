import { assert, describe, it } from "@effect/vitest";
import { gridOf } from "@/panels/grid/counts";
import { playingOn, sorted } from "@/panels/grid/order";
import { WEEK } from "@/test/slates";

const { days, rows } = gridOf(WEEK);

const clubs = (found: readonly { club: string }[]) => found.map((r) => r.club);

describe("sorted", () => {
  it("defaults to the most games that fit your lineup, then the most games, then by name", () => {
    // DEN fits 2; BOS and LAL fit 1 in 3 games each; MIA and NYK fit none in 2; PHX none in 1.
    assert.deepEqual(clubs(sorted(rows, null, days)), ["DEN", "BOS", "LAL", "MIA", "NYK", "PHX"]);
  });

  it("orders by a figure clicked, ties in the default order", () => {
    assert.deepEqual(clubs(sorted(rows, { column: "B2B", descending: true }, days)).slice(0, 2), ["LAL", "DEN"]);

    assert.deepEqual(clubs(sorted(rows, { column: "Games", descending: false }, days))[0], "PHX");
  });

  it("orders by name, Z first descending", () => {
    assert.deepEqual(clubs(sorted(rows, { column: "Team", descending: true }, days))[0], "PHX");

    assert.deepEqual(clubs(sorted(rows, { column: "Team", descending: false }, days))[0], "BOS");
  });

  it("puts the clubs playing a day first when its column is clicked", () => {
    assert.deepEqual(clubs(sorted(rows, { column: "Fri 4 Dec", descending: true }, days)).slice(0, 2), ["DEN", "BOS"]);
  });
});

describe("playingOn", () => {
  it("keeps the clubs playing on every day checked, and everyone with none", () => {
    assert.deepEqual(clubs(playingOn(rows, ["Tue 1 Dec"], days)), ["DEN", "LAL"]);

    assert.deepEqual(clubs(playingOn(rows, ["Mon 30 Nov", "Tue 1 Dec"], days)), ["LAL"]);

    assert.lengthOf(playingOn(rows, [], days), rows.length);
  });

  it("ignores a day the week does not hold", () => {
    assert.lengthOf(playingOn(rows, ["Sun 6 Dec"], days), rows.length);
  });
});
