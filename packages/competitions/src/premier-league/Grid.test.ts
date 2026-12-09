import { assert, describe, it } from "@effect/vitest"
import { fixture, gameweek, player } from "../support/Fpl"
import { strength, ticker, tone } from "./Grid"

describe("FPL's fixture ticker", () => {
  it("colours difficulty as FPL does, and rates nothing for an unrated match", () => {
    assert.deepStrictEqual([tone(1), tone(3), tone(5)], ["good", "neutral", "warning"])
    assert.deepStrictEqual(strength(0), [])
    assert.deepStrictEqual(strength(4)[0]?.detail, "FDR 4")
  })

  it("rates each side's match as FPL rates it for that side, a double each apart, and counts blanks and doubles", () => {
    const weeks = [gameweek(1, "2026-08-15T10:00:00Z"), gameweek(2, "2026-08-22T10:00:00Z")]
    const grid = ticker(
      weeks,
      [
        fixture(1, "ARS", "LIV", { homeDifficulty: 2, awayDifficulty: 4 }),
        fixture(1, "CHE", "ARS", { homeDifficulty: 3, awayDifficulty: 5 }),
        fixture(3, "ARS", "CHE"),
        fixture(null, "ARS", "CHE"),
      ],
      ["ARS", "LIV", "CHE", "MCI"],
      [[player({ id: 1, team: "ARS" })], [player({ id: 2, team: "LIV" })]],
    )
    const ars = grid.rows.find((r) => r.club === "ARS")!

    assert.deepStrictEqual(grid.periods.map((p) => [p.key, p.label, p.title]), [["1", "GW1", "Gameweek 1"], ["2", "GW2", "Gameweek 2"]])
    assert.deepStrictEqual(grid.rows.map((r) => r.club), ["ARS", "CHE", "LIV", "MCI"])
    assert.deepStrictEqual(ars.games[0]?.map((g) => [g.opponent, g.strength[0]?.rank]), [["LIV", 2], ["CHE", 5]])
    assert.deepStrictEqual(ars.figures, { "Σ": 7, Blank: 1, "×2": 1 })
    assert.deepStrictEqual([ars.yours, grid.rows.find((r) => r.club === "LIV")?.theirs], [1, 1])
    assert.deepStrictEqual(grid.rows.find((r) => r.club === "MCI")?.figures, { "Σ": 0, Blank: 2, "×2": 0 })
    assert.deepStrictEqual([grid.period, grid.numbered, grid.idle, grid.figures.map((f) => f.label)], ["gameweek", true, "blank", ["Σ", "Blank", "×2"]])
    assert.deepStrictEqual(ticker(weeks, [], []).rows, [])
  })
})
