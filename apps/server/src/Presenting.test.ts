import { assert, describe, it } from "@effect/vitest"
import { Make, Shapes } from "@fo/domain"
import * as Presenting from "./Presenting"

const forecast = (win: number, provisional = false) => ({
  win,
  margin: { low: -11.6, median: 2, high: -0.4 },
  simulations: 10,
  moves: {},
  best_move: "",
  categories: {},
  provisional,
  ranges: {},
})

describe("the week as a page shows it", () => {
  it("leads with the chance of winning and its margins, provisional where the schedule is not final", () => {
    const shown = Presenting.week({ summary: Shapes.summary({ headline: [Make.stat({ label: "Bank", value: "£0.8m" })] }), forecast: forecast(0.614) })
    assert.deepStrictEqual(
      shown.headline.map((s) => [s.label, s.value, s.tone]),
      [
        ["Win chance", "61% · margin -12 to -0", "good"],
        ["Bank", "£0.8m", "neutral"],
      ],
    )
    assert.strictEqual(Presenting.winChance(forecast(0.3, true)).value, "30% · margin -12 to -0 · provisional")
    assert.strictEqual(Presenting.winChance(forecast(0.3)).tone, "warning")
    assert.strictEqual(Presenting.winChance({ ...forecast(0.5), margin: { low: 1, median: 2, high: 3 } }).value, "50% · margin +1 to +3")
    assert.isNull(Presenting.week({ summary: Shapes.summary(), forecast: null }).actions)
  })

  it("says each priced item's effect on the chance in words", () => {
    const item = (win_change: number | null) => Make.action({ kind: "lineup", urgency: "soon", title: "T", reason: "R", win_change })
    const shown = Presenting.week({ summary: Shapes.summary({ actions: [item(0.028), item(-0.004), item(0.0001), item(null)] }), forecast: null })
    assert.deepStrictEqual(
      shown.actions?.map((a) => a.chance && [a.chance.value, a.chance.tone]),
      [["+2.8% to win", "good"], ["−0.4% to win", "warning"], ["no change to win", "neutral"], null],
    )
  })
})
