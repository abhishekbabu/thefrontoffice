import { assert, describe, it } from "@effect/vitest";
import type { Slate } from "@/lib/types";
import { gridOf, median } from "@/panels/grid/counts";
import { fixture, WEEK } from "@/test/slates";

describe("median", () => {
  it("is the middle count, the mean of the two middles for an even number, and 0 for none", () => {
    assert.strictEqual(median([6, 2, 4]), 4);

    assert.strictEqual(median([4, 2, 6, 2]), 3);

    assert.strictEqual(median([]), 0);
  });
});

describe("gridOf", () => {
  const grid = gridOf(WEEK);

  const row = (club: string) => grid.rows.find((r) => r.club === club);

  it("has a row per club, alphabetical, and counts the teams playing each day", () => {
    assert.deepEqual(
      grid.rows.map((r) => r.club),
      ["BOS", "DEN", "LAL", "MIA", "NYK", "PHX"],
    );

    assert.deepEqual(
      grid.days.map((d) => d.teams),
      [4, 2, 6, 2],
    );
  });

  it("calls a day an off-night where fewer teams play than on the week's median day", () => {
    // The median of 4, 2, 6 and 2 is 3.
    assert.deepEqual(
      grid.days.map((d) => d.off),
      [false, true, false, true],
    );
  });

  it("names each game's opponent, away or at home, with that defense's softness", () => {
    assert.deepEqual(row("LAL")?.cells[0], { opponent: "BOS", away: false, defense: "softest of 30", tone: "good" });

    assert.deepEqual(row("LAL")?.cells[1], { opponent: "DEN", away: true, defense: "", tone: "neutral" });

    assert.isNull(row("LAL")?.cells[3]);
  });

  it("counts games, fits, off-nights and back-to-backs per club", () => {
    // LAL plays Mon, Tue, Wed: two back-to-backs, one off-night, and Tuesday its only night with a slot open.
    assert.deepInclude(row("LAL"), { games: 3, fits: 1, offNights: 1, backToBacks: 2 });

    // DEN plays Tue, Wed, Fri: Thursday breaks the run, and both off-nights have slots open.
    assert.deepInclude(row("DEN"), { games: 3, fits: 2, offNights: 2, backToBacks: 1 });
  });

  it("counts a position's fits only on days a slot it can fill is open, any position's as before", () => {
    const centre = gridOf(WEEK, "C").rows;

    // Tuesday's open slots take guards only, Friday's a centre: LAL plays only Tuesday of the two, DEN both.
    assert.deepInclude(centre.find((r) => r.club === "LAL"), { fits: 0 });

    assert.deepInclude(centre.find((r) => r.club === "DEN"), { fits: 1 });

    assert.deepInclude(gridOf(WEEK, "PG").rows.find((r) => r.club === "LAL"), { fits: 1 });

    assert.deepInclude(gridOf(WEEK, "").rows.find((r) => r.club === "DEN"), { fits: 2 });
  });

  it("carries the rostered players each side has on a club", () => {
    assert.deepInclude(row("LAL"), { yours: 2, theirs: 1 });

    assert.deepInclude(row("PHX"), { yours: 0, theirs: 0 });
  });

  it("lists a club the slate names with no game at all, with nothing in its cells", () => {
    const idle: Slate["clubs"][number] = { club: "UTA", yours: 1, theirs: 0, defense: "", tone: "neutral" };

    const found = gridOf({ ...WEEK, clubs: [...WEEK.clubs, idle] }).rows.find((r) => r.club === "UTA");

    assert.deepInclude(found, { games: 0, fits: 0, yours: 1 });
  });

  it("leaves out a game on a day the slate does not count", () => {
    const stray = fixture("Sat 5 Dec", "POR", "SAC");

    assert.notInclude(
      gridOf({ ...WEEK, games: [...WEEK.games, stray] }).rows.map((r) => r.club),
      "SAC",
    );
  });
});
