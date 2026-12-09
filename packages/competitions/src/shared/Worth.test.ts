import { assert, describe, it } from "@effect/vitest"
import { blend, usage, USAGE_SWING } from "./Worth"

const options = { steadyFrom: 60, swingsBy: 45, fewest: 3 }

describe("a player's worth, as every competition reads it", () => {
  it("blends form and outlook evenly, either alone where the other is unknown", () => {
    assert.strictEqual(blend(4, 6), 5)
    assert.strictEqual(blend(null, 6), 6)
    assert.strictEqual(blend(4, null), 4)
    assert.isNull(blend(null, null))
  })

  it("nudges a steady role up, a swinging one down, and says nothing on too few games", () => {
    assert.strictEqual(usage([90, 90], options), 1)
    assert.strictEqual(usage([90, 70, 60], options), 1 + USAGE_SWING)
    assert.strictEqual(usage([90, 20, 40], options), 1 - USAGE_SWING)
    assert.strictEqual(usage([30, 40, 50], options), 1)
  })

  it("does not read a role that grew as a swing", () => {
    assert.strictEqual(usage([10, 30, 80], options), 1)
    assert.strictEqual(usage([80, 10, 30], { ...options, grew: true }), 1)
  })
})
