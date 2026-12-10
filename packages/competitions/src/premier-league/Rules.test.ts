import { assert, describe, it } from "@effect/vitest"
import { catalog, fixture, pick, player, squad, stat } from "../support/Fpl"
import * as Rules from "./Rules"

const result = (event: number, transfersMade = 0) => ({ event, points: 50, transfersMade, transfersCost: 0 })

describe("the rules of the game", () => {
  it("lets a doubt play and a nought or a ruled-out status not, and counts on a start only above 75%", () => {
    assert.isTrue(Rules.plays(player({ id: 1, status: "d", chanceOfPlaying: 50 })))
    assert.isFalse(Rules.plays(player({ id: 1, chanceOfPlaying: 0 })))
    assert.isFalse(Rules.plays(player({ id: 1, status: "i" })))
    assert.isTrue(Rules.likely(player({ id: 1, chanceOfPlaying: 75 })))
    assert.isFalse(Rules.likely(player({ id: 1, chanceOfPlaying: 50 })))
    assert.isTrue(Rules.likely(player({ id: 1 })))
  })

  it("banks a free transfer a gameweek after the first, spends what was used, and caps the bank at five", () => {
    assert.strictEqual(Rules.freeTransfers([], 5, []), 1)
    assert.strictEqual(Rules.freeTransfers([result(1), result(2), result(3)], 4, []), 3)
    assert.strictEqual(Rules.freeTransfers([result(1), result(2, 3), result(3)], 4, []), 2)
    assert.strictEqual(Rules.freeTransfers([1, 2, 3, 4, 5, 6, 7, 8].map((week) => result(week)), 9, []), 5)
    // A Wildcard week leaves the bank as it was; another chip's week counts as usual.
    assert.strictEqual(Rules.freeTransfers([result(1), result(2, 8), result(3)], 4, [{ name: "wildcard", event: 2 }, { name: "bboost", event: 3 }]), 2)
    // Only gameweeks before the one asked about count, whatever order the history comes in.
    assert.strictEqual(Rules.freeTransfers([result(3), result(1), result(2), result(9)], 3, []), 2)
  })

  it("leaves a chip to play only in a window covering the week it has not been spent in, and names one in play", () => {
    const issued = [
      { name: "wildcard", startEvent: 2, stopEvent: 19 },
      { name: "wildcard", startEvent: 20, stopEvent: 38 },
      { name: "freehit", startEvent: 2, stopEvent: 19 },
    ]
    const played = [{ name: "wildcard", event: 5 }]

    assert.deepStrictEqual(Rules.chipsLeft(issued, played, 10).map((c) => c.name), ["freehit"])
    assert.deepStrictEqual(Rules.chipsLeft(issued, played, 25).map((c) => c.name), ["wildcard"])
    assert.deepStrictEqual(Rules.chipInPlay([...played, { name: "bboost", event: 6 }], 5), { name: "wildcard", event: 5 })
    assert.isUndefined(Rules.chipInPlay(played, 6))
  })

  it("joins picks to the players they name in pick order, a player the catalog lacks left out", () => {
    const roster = Rules.roster(
      squad([pick(2, 12), pick(1, 1, { isCaptain: true, multiplier: 2 }), pick(9, 2)]),
      catalog(player({ id: 1 }), player({ id: 2 })),
    )

    assert.deepStrictEqual(Rules.players(roster).map((p) => p.id), [1, 2])
    assert.deepStrictEqual(Rules.starters(roster).map((p) => p.id), [1])
    assert.strictEqual(Rules.captain(roster)?.id, 1)
    assert.isNull(Rules.captain(Rules.roster(squad([pick(2, 1)]), catalog(player({ id: 2 })))))
  })

  it("scores the gameweek by each pick's multiplier once someone counted has played, nothing before", () => {
    const roster = Rules.roster(squad([pick(1, 1, { multiplier: 2 }), pick(2, 2), pick(3, 12)]), catalog(player({ id: 1 }), player({ id: 2 }), player({ id: 3 })))

    assert.isNull(Rules.scored(roster, new Map([[3, stat({ points: 9, minutes: 90 })]])))
    assert.strictEqual(Rules.scored(roster, new Map([[1, stat({ points: 6, minutes: 90 })], [2, stat({ points: 2 })]])), 14)
  })

  it("multiplies a row's points and projection for an armband, a bench row counted once", () => {
    assert.strictEqual(Rules.pointsOf(pick(1, 1, { multiplier: 3 }), stat({ points: 4 })), 12)
    assert.strictEqual(Rules.pointsOf(pick(1, 12), stat({ points: 4 })), 4)
    assert.strictEqual(Rules.projectedOf(pick(1, 1, { multiplier: 2 }), player({ id: 1, expectedThis: 2.5 })), 5)
  })

  it("lists each club's matches in a gameweek, a blank as none and a double as two, clubs in order", () => {
    const found = Rules.fixturesByClub([fixture(1, "ARS", "LIV"), fixture(1, "LIV", "CHE")], ["LIV", "MCI", "ARS", "LIV"])

    assert.deepStrictEqual([...found.keys()], ["ARS", "LIV", "MCI"])
    assert.deepStrictEqual(found.get("LIV")?.map((o) => [o.club, o.home]), [["ARS", false], ["CHE", true]])
    assert.deepStrictEqual(found.get("MCI"), [])
  })
})
