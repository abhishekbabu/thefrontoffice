import { assert, describe, it } from "@effect/vitest"
import { missAndLean, records, trackRecord } from "./Accuracy"
import { approximately, injuryStats } from "./Injuries"

describe("a projection source's record on one player", () => {
  it("reads his last six projected games, a game projected nothing counting for nothing", () => {
    const games = [[9, 0], [1, 2], [2, 2], [3, 2], [4, 2], [5, 2], [6, 2], [7, 2]] as const
    const found = trackRecord("FPL xP", games)

    assert.deepStrictEqual(found, { source: "FPL xP", games: 6, miss: 2.5, lean: 27 / 12 - 1 })
    assert.isNull(trackRecord("FPL xP", [[3, 0]]))
    assert.deepStrictEqual(records("FPL xP", []), [])
    assert.strictEqual(records("FPL xP", games).length, 1)
    assert.deepStrictEqual(missAndLean([[2, 0]]), [2, 0])
  })
})

describe("an injury's figures", () => {
  it("says the status, what is hurt, the day back and the latest word under the day it was said", () => {
    const stats = injuryStats("injured", {
      injury: "Knee",
      returns: { year: 2026, month: 11, day: 28 },
      comment: "Expected back 28 Nov",
      updated: { year: 2026, month: 11, day: 20 },
      url: "u",
    })

    assert.deepStrictEqual(stats.map((s) => [s.label, s.value]), [
      ["Status", "injured"],
      ["Body part", "Knee"],
      ["Back", "~28 Nov"],
      ["Fri 20 Nov", "Expected back 28 Nov"],
    ])
    assert.strictEqual(approximately({ year: 2026, month: 1, day: 3 }), "~3 Jan")
    assert.deepStrictEqual(injuryStats("Out", { comment: "out" }).map((s) => s.label), ["Status"])
    assert.deepStrictEqual(injuryStats("Out", { comment: "Hamstring" }).map((s) => s.label), ["Status", "Latest"])
  })
})
