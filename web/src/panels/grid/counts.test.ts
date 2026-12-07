import { assert, describe, it } from "@effect/vitest";
import { gridOf, strengthOf } from "@/panels/grid/counts";
import { WEEK, WEEKS } from "@/test/slates";

describe("gridOf", () => {
  const grid = gridOf(WEEK, []);

  const row = (club: string) => grid.rows.find((r) => r.club === club);

  it("counts the clubs playing in each period, a period with no games as none", () => {
    assert.deepEqual(
      grid.days.map((d) => d.teams),
      [4, 2, 6, 0, 2],
    );
  });

  it("counts a club's games and, where the league counts open slots, the ones that fit", () => {
    // LAL plays Mon, Tue, Wed: Tuesday is its only day with a slot open. DEN plays Tue, Wed, Fri: two open.
    assert.deepInclude(row("LAL"), { count: 3, fits: 1, yours: 2, theirs: 1 });

    assert.deepInclude(row("DEN"), { count: 3, fits: 2 });

    assert.deepEqual(row("DEN")?.figures, { Off: 2, B2B: 1 });
  });

  it("counts a day for the positions picked only where a slot one of them can fill is open", () => {
    const fits = (picked: string[], club: string) => gridOf(WEEK, picked).rows.find((r) => r.club === club)?.fits;

    // Tuesday's open slots take guards, Friday's a centre: LAL plays only Tuesday, DEN both.
    assert.deepEqual([fits(["C"], "LAL"), fits(["C"], "DEN"), fits(["PG"], "LAL"), fits(["PG", "C"], "DEN")], [0, 1, 1, 2]);
  });

  it("has no Fits where the league counts no open slots", () => {
    const weeks = gridOf(WEEKS, ["RB"]);

    assert.isFalse(weeks.fits);

    assert.isTrue(weeks.rows.every((r) => r.fits === null));
  });
});

describe("strengthOf", () => {
  const bos = WEEK.rows.find((r) => r.club === "LAL")?.games[0]?.[0];

  it("reads every position at once with nothing picked", () => {
    assert.deepInclude(bos && strengthOf(bos, []), { tone: "good", rank: 1, detail: "softest of 30" });
  });

  it("reads one position picked by its own rank and tone", () => {
    assert.deepInclude(bos && strengthOf(bos, ["C"]), { tone: "warning", rank: 30 });
  });

  it("reads several positions picked by their average rank on the scale, each still said", () => {
    // PG 1 and SF 9 of 30: 5 on average, inside the softest quarter though SF alone is middling.
    assert.deepInclude(bos && strengthOf(bos, ["PG", "SF"]), { tone: "good", rank: 5, detail: "the most to PGs; 9th-most to SFs" });

    // PG 1 and C 30: 15.5 on average, the middle of the scale.
    assert.deepInclude(bos && strengthOf(bos, ["PG", "C"]), { tone: "neutral", rank: 16 });
  });

  it("falls back to every position where none picked is read", () => {
    assert.deepInclude(bos && strengthOf(bos, ["PF"]), { tone: "good", detail: "softest of 30" });
  });
});
