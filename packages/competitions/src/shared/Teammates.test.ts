import { Make } from "@fo/domain"
import { assert, describe, it } from "@effect/vitest"
import * as Teammates from "./Teammates"

const outing = (game: number, team = "ARS", partial = false) => ({ game, team, partial })

describe("a split with a teammate", () => {
  it("parts his games for the club by whether the teammate played them, ignoring games elsewhere", () => {
    const mine = [outing(1), outing(2), outing(3), outing(4), outing(5, "LIV")]
    const theirs = [outing(2), outing(3, "ARS", true), outing(4, "CHE")]
    const found = Teammates.parted(mine, theirs, "ARS")

    assert.deepStrictEqual(found.without.map((g) => g.game), [1, 3])
    assert.deepStrictEqual(found.alongside.map((g) => g.game), [2])
  })

  it("finds who sat out one of his club's latest games, having played for it before", () => {
    const appearances = new Map([
      ["a", [outing(1), outing(2), outing(3)]],
      ["b", [outing(1), outing(3)]],
      ["c", [outing(3)]],
      ["d", []],
      ["e", [outing(1, "LIV"), outing(2, "ARS")]],
    ])
    assert.deepStrictEqual([...Teammates.recentlyAbsent(appearances, 3)].sort(), ["b", "e"])
  })

  it("says the games and both sides, the one that counts first", () => {
    assert.strictEqual(Teammates.games(1), "1 game")
    assert.strictEqual(Teammates.games(3), "3 games")
    assert.strictEqual(Teammates.heading(false, "Brock Bowers", "TE, O"), "Without Brock Bowers (TE, O)")
    assert.strictEqual(Teammates.heading(true, "A", "x", ["B", "y"]), "With A (x), B (y)")
    assert.strictEqual(Teammates.figures(false, "6.10", 3, "8.60", 5), "6.10/game in 3 games · 8.60 with")
    assert.strictEqual(Teammates.figures(false, "6.10", 1, null, 0), "6.10/game in 1 game · never with")
    assert.strictEqual(Teammates.figures(true, "6.10", 3, "8.60", 1, " pts"), "8.60 pts in 1 game · 6.10 without in 3 games")
    assert.strictEqual(Teammates.figures(true, "6.10", 3, null, 0), "never with · 6.10 without in 3 games")
  })

  it("tones the split by whether the figure that counts is the better, and its direction by the gain", () => {
    assert.strictEqual(Teammates.tone(false, 6, null), "neutral")
    assert.strictEqual(Teammates.tone(false, 8, 6), "good")
    assert.strictEqual(Teammates.tone(true, 8, 6), "warning")
    assert.strictEqual(Teammates.direction(false, -1), "leans")
    assert.strictEqual(Teammates.direction(true, 2), "behind")
    assert.strictEqual(Teammates.direction(false, null), "boosted")
  })

  it("carries a split as the API does, defaults where the competition says nothing", () => {
    const mate = Make.roleTeammate({ name: "A" })
    const bare = Teammates.dependence([mate], { back: false, label: "L", figures: "F" })
    const full = Teammates.dependence([mate], {
      back: true,
      label: "L",
      figures: "F",
      measure: "pts",
      without: 6,
      games: 3,
      alongside: 8,
      alongsideGames: 2,
      gain: -2,
      tone: "good",
    })

    assert.deepStrictEqual(
      [bare.direction, bare.measure, bare.without, bare.games, bare.alongside, bare.alongside_games, bare.tone],
      ["boosted", "", null, 0, null, 0, "neutral"],
    )
    assert.deepStrictEqual(
      [full.direction, full.measure, full.without, full.games, full.alongside, full.alongside_games, full.tone],
      ["leans", "pts", 6, 3, 8, 2, "good"],
    )
  })
})
