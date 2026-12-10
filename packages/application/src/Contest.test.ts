import { assert, describe, it } from "@effect/vitest"
import { type Action, Shapes, type Simulation } from "@fo/domain"
import * as Contest from "./Contest"

const FORECAST: Simulation.Forecast = {
  win: 0.6,
  margin: { low: -5, median: 3, high: 11 },
  simulations: 100,
  moves: {},
  best_move: "",
  categories: {},
  provisional: false,
  ranges: {},
}

const action = (title: string, win_change: number | null, hidden: "dismissed" | null = null): Action => ({
  kind: "lineup",
  urgency: "soon",
  key: "",
  title,
  reason: "",
  when: "",
  deadline: null,
  player_id: "",
  replaces: "",
  drop: "",
  pickup: null,
  claim: null,
  win_change,
  swings: [],
  costs: [],
  day: null,
  evidence: [],
  players: [],
  verdict: null,
  stale: false,
  mark: { hidden, snoozed_until: null, resurfaced: false },
  gain: null,
  ranges: null,
  chance: null,
  fingerprint: "",
})

describe("a points week's contest", () => {
  it("carries the forecast's chance and margin, and each shown move that raises it, most first", () => {
    const summary = Shapes.summary({
      actions: [action("Small", 0.01), { ...action("Big", 0.05), key: "big" }, action("Hidden", 0.2, "dismissed"), action("Worse", -0.02), action("Unpriced", null)],
    })
    const found = Contest.contest(summary, FORECAST)

    assert.strictEqual(found.format, "points")
    assert.strictEqual(found.win, 0.6)
    assert.deepStrictEqual(found.moves.map((m) => [m.key, m.win_change]), [["big", 0.05], ["Small", 0.01]])
    assert.deepStrictEqual([found.games_mine, found.games_theirs], [null, null])
  })

  it("counts a side's games left by its starts where the provider counts them, else by its rows", () => {
    const spot = (games_left: number | null) => Shapes.spot({ player: "P", detail: "", value: "", games_left })
    const rows = Shapes.side({ name: "Mine", lineup: [spot(2), spot(null), spot(1)] })

    assert.strictEqual(Contest.gamesLeft(rows), 3)
    assert.strictEqual(Contest.gamesLeft({ ...rows, starts_left: 7 }), 7)
    assert.isNull(Contest.gamesLeft(Shapes.side({ name: "Empty" })))
    assert.isNull(Contest.gamesLeft(null))
  })
})
