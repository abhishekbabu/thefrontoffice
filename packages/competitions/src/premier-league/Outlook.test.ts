import { assert, describe, it } from "@effect/vitest"
import { catalog, fixture, instant, pick, player, squad } from "../support/Fpl"
import * as Outlook from "./Outlook"
import { roster } from "./Rules"

describe("a squad's gameweeks ahead", () => {
  it("lists each club's matches by gameweek in kickoff order, one not yet given a time last, one with no gameweek left out", () => {
    const by = Outlook.ticker([
      fixture(2, "ARS", "LIV", { homeDifficulty: 4 }),
      fixture(2, "CHE", "ARS", { kickoff: instant("2026-08-22T15:00:00Z"), awayDifficulty: 2 }),
      fixture(null, "ARS", "MCI"),
    ])

    assert.deepStrictEqual(Outlook.runOf("ARS", [1, 2], by), [
      { week: 1, games: [] },
      {
        week: 2,
        games: [
          { opponent: "CHE", home: false, difficulty: 2 },
          { opponent: "LIV", home: true, difficulty: 4 },
        ],
      },
    ])
  })

  it("covers five gameweeks from the first, stopping at the season's last", () => {
    assert.deepStrictEqual(Outlook.weeksFrom(3, 38), [3, 4, 5, 6, 7])
    assert.deepStrictEqual(Outlook.weeksFrom(36, 38), [36, 37, 38])
  })

  it("rows only a player with a blank, a double, a hard stretch or a doubt, and names each week that blanks or doubles", () => {
    const team = roster(
      squad([pick(1, 1), pick(2, 2), pick(3, 3)]),
      catalog(
        player({ id: 1, team: "ARS", name: "Saka" }),
        player({ id: 2, team: "LIV", name: "Salah", chanceOfPlaying: 75 }),
        player({ id: 3, team: "MCI", name: "Rodri" }),
      ),
    )
    const fixtures = [
      fixture(1, "ARS", "LIV", { homeDifficulty: 5, awayDifficulty: 5 }),
      fixture(2, "ARS", "MCI", { homeDifficulty: 4 }),
      fixture(2, "LIV", "ARS", { awayDifficulty: 4 }),
      fixture(3, "MCI", "LIV"),
    ]
    const found = Outlook.outlook(team, fixtures, [1, 2, 3])

    assert.deepStrictEqual(found.runs.map((run) => [run.player, run.flags]), [
      ["Saka", ["double GW2", "blank GW3", "3 hard"]],
      ["Salah", ["doubt 75%"]],
      ["Rodri", ["blank GW1"]],
    ])
    assert.strictEqual(found.clear, 0)
    assert.deepStrictEqual(found.warnings.map((w) => [w.label, w.value, w.tone]), [
      ["GW1", "1 blank: Rodri", "warning"],
      ["GW2", "1 double: Saka", "good"],
      ["GW3", "1 blank: Saka", "warning"],
    ])
    assert.deepStrictEqual(Outlook.outlook(team, fixtures, []).runs, [])
  })
})
