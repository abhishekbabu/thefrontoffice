import { assert, describe, it } from "@effect/vitest"
import { flags, refusal } from "./Capabilities"

describe("what a competition offers", () => {
  it("flags each port it implements, and grades calls where any graded port is there", () => {
    const offered = flags(new Set(["PlayerSearchProvider", "ProjectionHistoryProvider"]))

    assert.isTrue(offered["searches_players"])
    assert.isFalse(offered["finds_trades"])
    assert.isTrue(offered["grades_calls"])
    assert.isFalse(flags(new Set())["grades_calls"])
    // A port no picker offers carries no flag.
    assert.notProperty(offered, "")
  })

  it("words a refusal by its port, and by the port's name where the table has none", () => {
    assert.strictEqual(refusal("TeamNeedsProvider"), "reading each team's needs")
    assert.strictEqual(refusal("MoveBudgetProvider"), "MoveBudgetProvider")
  })
})
