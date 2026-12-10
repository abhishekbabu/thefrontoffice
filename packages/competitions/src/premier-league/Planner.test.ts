import { assert, describe, it } from "@effect/vitest"
import { Make } from "@fo/domain"
import { Fpl } from "@fo/platforms"
import { catalog, fixture, gameweek, pick, player, squad } from "../support/Fpl"
import type { Plan } from "./Actions"
import { bestFifteen } from "./FreeHit"
import * as Planner from "./Planner"
import { bestLineup, roster } from "./Rules"
import { makeValuation, type Worth } from "./Worth"

/** Fifteen in pick order, every club a different one so no club rule binds. */
const POSITIONS = ["GKP", "DEF", "DEF", "DEF", "DEF", "MID", "MID", "MID", "MID", "FWD", "FWD", "GKP", "DEF", "MID", "FWD"]
const SQUAD = POSITIONS.map((position, i) => player({ id: i + 1, name: `P${i + 1}`, position, team: `C${i}`, cost: 50 }))
const MARKET = [
  player({ id: 20, name: "Star", position: "MID", team: "C20", cost: 90 }),
  player({ id: 21, name: "Cheap", position: "FWD", team: "C21", cost: 40 }),
]

const worth = (week: number, weeks: ReadonlyArray<number>): Worth => ({
  week,
  horizon: weeks.reduce((a, b) => a + b, 0),
  form: week,
  outlook: week,
  projected: true,
  underlying: null,
  fixtures: [],
  availability: 1,
  usage: 1,
  weeks,
})

const WEEKS = new Map([
  [16, [fixture(16, "C0", "C1")]],
  [17, [fixture(17, "C0", "C1")]],
])

const plan = (fields: Partial<Plan> = {}): Plan => ({
  roster: roster(squad(POSITIONS.map((_, i) => pick(i + 1, i + 1)), { bank: 40 }), catalog(...SQUAD)),
  value: makeValuation(
    new Map([
      ...SQUAD.map((p) => [p.id, worth(2, [2, 2])] as const),
      [20, worth(9, [9, 9])],
      [21, worth(1, [1, 1])],
    ]),
    WEEKS,
  ),
  upcoming: gameweek(16, "2026-12-12T13:30:00Z"),
  allowance: 1,
  selling: new Map(),
  market: MARKET,
  chips: [],
  played: [],
  untouchable: new Set(),
  ...fields,
})

describe("what the planner is handed for an FPL squad", () => {
  it("hands no gameweeks once the season is over, the transfers it was rationed by kept, one free where none says", () => {
    const over = Planner.inputs(plan(), [], true)
    assert.deepStrictEqual(over.periods, [])
    assert.deepStrictEqual([over.allowance.amount, over.allowance.hit], [1, 4])
  })

  it("hands each gameweek of the horizon, the transfers clearing the margin, and each chip left as its own boost", () => {
    const chips: ReadonlyArray<Fpl.Chip> = [
      { name: "bboost", startEvent: 2, stopEvent: 19 },
      { name: "3xc", startEvent: 17, stopEvent: 19 },
      { name: "wildcard", startEvent: 2, stopEvent: 16 },
      { name: "freehit", startEvent: 2, stopEvent: 19 },
      { name: "manager", startEvent: 2, stopEvent: 19 },
    ]
    const budget = [Make.moveBudget({ kind: "transfers", amount: 2, hit: 4 })]
    const found = Planner.inputs(plan({ chips }), budget, false)

    assert.deepStrictEqual(found.periods.map((p) => [p.label, p.base]), [["GW16", 24], ["GW17", 24]])
    assert.deepStrictEqual(found.candidates.map((m) => [m.move_id, m.gains]), [["20:6", [14, 14]]])
    assert.deepStrictEqual(
      found.boosts.map((b) => [b.key, b.periods, b.gains, b.frees_moves, b.rebuilds, b.later]),
      [
        ["bboost:2-19", [16, 17], [8, 8], false, false, 2],
        ["wildcard:2-16", [16], [], true, false, 0],
        ["freehit:2-19", [16, 17], [14, 14], false, true, 2],
        ["3xc:17-19", [17], [2, 2], false, false, 2],
      ],
    )
    assert.strictEqual(found.funds_label, "£4.0m")
    assert.strictEqual(found.room["C0"], 2)
    // Jointly, as Python scores them: the transfer made and the bench boosted on the squad it leaves.
    assert.strictEqual(found.lineups?.expected(0, new Set(["20:6"]), "bboost:2-19"), 46)
    assert.strictEqual(found.lineups?.expected(0, new Set(), "freehit:2-19"), 38)
    assert.strictEqual(found.lineups?.expected(1, new Set(["unknown"]), "3xc:17-19"), 26)

    const active = Planner.inputs(plan({ chips }), [Make.moveBudget({ kind: "transfers", amount: 1, hit: 0, chip: "Wildcard" })], false)
    assert.deepStrictEqual(active.boosts.map((b) => b.periods), [[17], [17], [17]])
  })
})

describe("a Free Hit's fifteen", () => {
  const value = (p: Fpl.Player) => (p.id === 20 ? 9 : p.id === 21 ? 1 : 2)

  it("buys the best eleven the money allows, and keeps the squad where nothing better fits", () => {
    // As Python picks them, from the same squad and market.
    const rich = bestFifteen(SQUAD, MARKET, 40, value, new Map())
    assert.deepStrictEqual(rich.map((p) => p.id), [12, 4, 5, 13, 20, 7, 8, 9, 10, 11, 15, 1, 2, 3, 6])
    assert.strictEqual(bestLineup(rich, value).points, 38)
    assert.deepStrictEqual(bestFifteen(SQUAD, MARKET, 0, value, new Map([[6, 30]])), SQUAD)
  })
})
