import { assert, describe, it } from "@effect/vitest"
import { Make, Planning as Inputs, Stats } from "@fo/domain"
import * as Planning from "./Planning"

const move = (id: string, gains: ReadonlyArray<number>, fields: Partial<Inputs.CandidateMove> = {}): Inputs.CandidateMove => ({
  move_id: id,
  title: id,
  add_id: `in${id}`,
  add_name: "",
  drop_id: `out${id}`,
  drop_name: "",
  gains,
  cost: 0,
  joins: "",
  leaves: "",
  ...fields,
})

const periods = (n: number) => Array.from({ length: n }, (_, i) => ({ period: 10 + i, label: `GW${10 + i}`, base: 50 }))

/** Inputs scored by each move's gains added up: no lineups to re-pick. */
const inputs = (fields: Partial<Inputs.PlanInputs> = {}) =>
  Inputs.planInputs({
    allowance: Make.moveBudget({ kind: "transfers", amount: 1, hit: 4 }),
    renewal: { per_period: 1, cap: 5, rolls: true },
    periods: periods(3),
    ...fields,
  })

describe("the moves worth making over the periods ahead", () => {
  it("plans nothing with no periods, and labels a span by its first and last", () => {
    const empty = Planning.planMoves(inputs({ periods: [] }))
    assert.strictEqual(empty.span, "")
    assert.isNull(empty.now)
    assert.strictEqual(Planning.span(periods(1)), "GW10")
    assert.strictEqual(Planning.span([{ period: 1, label: "Week 1", base: 0 }, { period: 4, label: "Round 4", base: 0 }]), "Week 1–Round 4")
  })

  it("makes the free move worth most now, keeps a free one for later where it gains more then, and takes a hit only for a clear gain", () => {
    const plan = Planning.planMoves(
      inputs({
        candidates: [move("a", [3, 3, 3]), move("b", [0, 9, 9]), move("c", [0.5, 0.5, 0.5]), move("d", [-1, -1, -1])],
        funds: 10,
        funds_label: "£1.0m",
      }),
    )
    const made = plan.best.steps.map((s) => s.moves.map((m) => m.move_id))
    assert.deepStrictEqual(made[0], ["a"])
    assert.deepStrictEqual(made[1], ["b"])
    assert.strictEqual(plan.best.gain, 3 * 3 + 9 + 9 + 0.5)
    assert.strictEqual(plan.now?.steps.slice(1).every((s) => s.moves.length === 0), true)
    assert.strictEqual(plan.funds, "£1.0m")
    assert.isAtMost(plan.alternatives.length, Planning.ALTERNATIVES)
  })

  it("never overspends the funds or overfills a club, nor brings in the same player twice", () => {
    const plan = Planning.planMoves(
      inputs({
        allowance: Make.moveBudget({ kind: "transfers", amount: 3, hit: 0 }),
        renewal: { per_period: 1, cap: null, rolls: false },
        candidates: [
          move("rich", [9, 9, 9], { cost: 20 }),
          move("x", [5, 5, 5], { joins: "ARS", leaves: "CHE" }),
          move("y", [4, 4, 4], { joins: "ARS", leaves: "LIV", add_id: "iny" }),
          move("z", [3, 3, 3], { add_id: "iny" }),
        ],
        funds: 10,
        room: { ARS: 1, CHE: 0, LIV: 2 },
      }),
    )
    const all = plan.best.steps.flatMap((s) => s.moves.map((m) => m.move_id))
    assert.notInclude(all, "rich")
    assert.isFalse(all.includes("x") && all.includes("y"))
    assert.isFalse(all.includes("y") && all.includes("z"))
    assert.isFalse(plan.best.steps.some((s) => s.rolled))
  })

  it("plays a boost where it beats keeping it, frees moves under a chip already played, and rebuilds under a Free Hit", () => {
    const bench = Inputs.boost({ name: "Bench Boost", key: "bboost:1", periods: [11], gains: [1, 8, 1] })
    const kept = Inputs.boost({ name: "Triple Captain", periods: [10, 11, 12], gains: [2, 2, 2], later: 20 })
    const rebuild = Inputs.boost({ name: "Free Hit", periods: [12], gains: [0, 0, 6], rebuilds: true })
    const wildcard = Inputs.boost({ name: "Wildcard", periods: [10, 11, 12], frees_moves: true, later: 1 })
    const plan = Planning.planMoves(
      inputs({ boosts: [bench, kept, rebuild, wildcard], candidates: [move("a", [2, 2, 2]), move("b", [2, 2, 2]), move("c", [2, 2, 2])] }),
    )
    // As Python plans it: the Wildcard frees all three moves at once, and a Free Hit then adds nothing over them.
    assert.deepStrictEqual(
      plan.best.steps.map((s) => s.boost),
      ["Wildcard", "Bench Boost", ""],
    )
    assert.strictEqual(plan.best.gain, 26)
    const alone = Planning.planMoves(inputs({ boosts: [rebuild] }))
    assert.deepStrictEqual(
      alone.best.steps.map((s) => [s.boost, s.expected]),
      [
        ["", 50],
        ["", 50],
        ["Free Hit", 56],
      ],
    )

    const played = Planning.planMoves(
      inputs({ allowance: Make.moveBudget({ kind: "transfers", amount: 0, hit: 4, chip: "Wildcard" }), candidates: [move("a", [2, 2, 2]), move("b", [2, 2, 2])] }),
    )
    assert.deepStrictEqual(played.best.steps[0]?.moves.length, 2)
    assert.deepStrictEqual([played.best.steps[0]?.boost, played.best.steps[0]?.hits], ["Wildcard", 0])
  })

  it("reads a boost's bar off an ordinary week of the plan's: the median, and the best of the weeks left past it", () => {
    assert.strictEqual(Planning.threshold([5], 3), Infinity)
    assert.strictEqual(Planning.threshold([1, 2, 3], 1), 2)
    assert.isAbove(Planning.threshold([1, 2, 3, 10], 20), Planning.threshold([1, 2, 3, 10], 2))
  })
})

describe("the normal's inverse", () => {
  it("reads each tail as AS241 does, and refuses a chance outside (0, 1)", () => {
    assert.strictEqual(Stats.invCdf(0.5), 0)
    assert.strictEqual(Stats.invCdf(0.01), -2.3263478740408408)
    assert.strictEqual(Stats.invCdf(0.999), 3.090232306167813)
    assert.strictEqual(Stats.invCdf(1e-10), -6.361340902404056)
    assert.strictEqual(Stats.invCdf(1e-30, 1, 2), 1 + 2 * Stats.invCdf(1e-30))
    assert.throws(() => Stats.invCdf(0))
    assert.throws(() => Stats.invCdf(1))
  })
})
