import { assert, describe, it } from "@effect/vitest"
import { createHash } from "node:crypto"
import { readFileSync } from "node:fs"
import * as Fingerprint from "./Fingerprint"
import * as Make from "./Make"
import type { Action } from "./models/Week"
import * as Simulation from "./Simulation"

/** The to-do items Python built, each with its computed fingerprint: `scripts/simulation_oracle.py`. */
const { forecasts } = JSON.parse(
  readFileSync(new URL("../../application/src/Simulation.fixture.json", import.meta.url), "utf8"),
) as { readonly forecasts: ReadonlyArray<{ readonly actions: ReadonlyArray<Action>; readonly ranked: ReadonlyArray<Action> }> }

describe("a to-do item's fingerprint", () => {
  it("is Python's for every item, evidence, players and non-ASCII text included", () => {
    const items = forecasts.flatMap(({ actions, ranked }) => [...actions, ...ranked])
    assert.isAbove(items.filter((item) => item.players.length > 0).length, 0)
    for (const item of items) assert.strictEqual(Fingerprint.of(item), item.fingerprint, item.title)
  })

  it("hashes as SHA-256 does, across block boundaries", () => {
    for (const length of [0, 3, 55, 56, 64, 119, 200]) {
      const bytes = new TextEncoder().encode("é".repeat(length))
      assert.strictEqual(Fingerprint.sha256(bytes), createHash("sha256").update(bytes).digest("hex"))
    }
  })

  it("is computed for an item built here, and moves when what it says does", () => {
    const item = Make.action({ kind: "chip", urgency: "later", title: "Play the Wildcard", reason: "Doubles ahead." })
    const said = Make.action({ kind: "chip", urgency: "later", title: "Play the Wildcard", reason: "Doubles ahead.\n\t\r\b\f\\" })

    assert.strictEqual(item.fingerprint.length, 12)
    assert.notStrictEqual(said.fingerprint, item.fingerprint)
  })
})

const range = (floor: number, median: number, ceiling: number) => ({ floor, median, ceiling, games: 1, unit: "" })

describe("a start read by both ranges", () => {
  it("chases a ceiling behind, protects a floor ahead, and leans on neither near even", () => {
    assert.strictEqual(Simulation.stance(0.3), "chase")
    assert.strictEqual(Simulation.stance(0.7), "protect")
    assert.isNull(Simulation.stance(0.52))
    assert.strictEqual(Simulation.end(range(1, 5, 9), "chase"), 9)
    assert.strictEqual(Simulation.end(range(1, 5, 9), "protect"), 1)
    assert.strictEqual(Simulation.end(range(1, 5, 9), null), 5)
  })

  it("turns a start only where the odds pick the lower median", () => {
    const steady = range(4, 6, 8)
    const boom = range(0, 5, 14)

    assert.strictEqual(Simulation.turned(boom, steady, 0.3), "chase")
    assert.isNull(Simulation.turned(boom, steady, 0.7))
    assert.isNull(Simulation.turned(boom, steady, 0.5))
    assert.isNull(Simulation.turned(steady, boom, 0.3))
    // Level at the end the odds value: the higher median breaks it, the first where both are level.
    assert.strictEqual(Simulation.preferred(range(0, 4, 9), range(0, 5, 9), 0.3).median, 5)
    assert.strictEqual(Simulation.preferred(range(0, 6, 9), range(0, 5, 9), 0.3).median, 6)
  })

  it("orders urgency most pressing first", () => {
    assert.deepStrictEqual((["later", "now", "soon"] as const).map(Simulation.urgencyRank), [2, 0, 1])
  })
})

describe("a matchup", () => {
  const player = (fields: Partial<Simulation.Outcomes> = {}) =>
    Simulation.outcomes({ player_id: "1", name: "One", projection: 1, samples: [1], ...fields })

  it("has begun once anything is on the board or a game is under way", () => {
    assert.isFalse(Simulation.begun(Simulation.matchupInput({ mine: [player()], theirs: [player()] })))
    assert.isTrue(Simulation.begun(Simulation.matchupInput({ mine: [player({ floor: 2 })], theirs: [] })))
    assert.isTrue(Simulation.begun(Simulation.matchupInput({ mine: [], theirs: [player({ remaining: 0.5 })] })))
  })
})
