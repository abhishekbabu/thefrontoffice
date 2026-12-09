import { assert, describe, it } from "@effect/vitest"
import { Make } from "@fo/domain"
import type { Fpl } from "@fo/platforms"
import { catalog, pick, player, squad } from "../support/Fpl"
import { roster } from "./Rules"
import { fixtureText, gameweek, marketCard, squadCards } from "./Views"

const value = (p: Fpl.Player) => p.id / 2

describe("an FPL player's row", () => {
  it("says his gameweek by its matches: a blank, one, a double, or more", () => {
    const saka = player({ id: 1, expectedPoints: 4.25 })

    assert.deepStrictEqual([gameweek(saka, 0, 1).label, gameweek(saka, 0, 1).tone], ["Blank", "warning"])
    assert.deepStrictEqual([gameweek(saka, 1, 1).label, gameweek(saka, 1, 1).tone], ["1 fixture", "neutral"])
    assert.deepStrictEqual([gameweek(saka, 2, 1).label, gameweek(saka, 2, 1).tone], ["Double", "good"])
    assert.strictEqual(gameweek(saka, 3, 1).label, "3 fixtures")
    // Half to even, as Python formats 4.25.
    assert.strictEqual(gameweek(saka, 1, 6.25).value, "4.2 xP · worth 6.2")
  })

  it("places a market row's gameweek only where the fixtures loaded and name his club", () => {
    const saka = player({ id: 1 })

    assert.isNull(marketCard(saka, value).this_week)
    assert.isNull(marketCard(saka, value, new Map([["LIV", 1]])).this_week)
    assert.strictEqual(marketCard(saka, value, new Map([["ARS", 2]])).this_week?.label, "Double")
    assert.isTrue(marketCard(player({ id: 2, status: "s" }), value).ruled_out)
  })

  it("slots a squad as captain, eleven and bench, with whose absence each one's points hang on", () => {
    const team = roster(
      squad([pick(1, 1, { isCaptain: true }), pick(2, 2), pick(3, 12)]),
      catalog(player({ id: 1 }), player({ id: 2 }), player({ id: 3 })),
    )
    const dependence = { ...Make.roleDependence({ direction: "boosted", teammates: [], back: false, measure: "pts", label: "Without X", figures: "" }) }
    const cards = squadCards(team, value, (p) => (p.id === 2 ? [dependence] : []))
    const plain = squadCards(team, value)

    assert.deepStrictEqual(cards.map((c) => [c.columns[Make.SLOT_COLUMN], c.lineup]), [["C", "starter"], ["XI", "starter"], ["BN", "bench"]])
    assert.deepStrictEqual(cards.map((c) => c.dependence === null), [true, false, true])
    assert.deepStrictEqual(plain.map((c) => c.dependences.length), [0, 0, 0])
  })

  it("says a club's matches as a row reads them, the opponent spelled as asked", () => {
    const at: Fpl.Opponent = { club: "MCI", difficulty: 4, home: false, started: false, finished: false, kickoff: null }
    const vs: Fpl.Opponent = { ...at, club: "LIV", difficulty: 2, home: true }

    assert.strictEqual(fixtureText([]), "no fixture")
    assert.strictEqual(fixtureText([vs, at]), "vs LIV (2), at MCI (4)")
    assert.strictEqual(fixtureText([vs], (club) => club.toLowerCase()), "vs liv (2)")
  })
})
