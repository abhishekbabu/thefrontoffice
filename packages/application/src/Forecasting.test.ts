import { assert, describe, it } from "@effect/vitest"
import { type Action, Simulation, Stats } from "@fo/domain"
import { readFileSync } from "node:fs"
import * as Forecasting from "./Forecasting"

/**
 * What the Python engines computed for the same inputs, recorded by
 * `scripts/simulation_oracle.py`: the TypeScript port must roll the same
 * dice in the same order, so every chance and range comes out the same.
 */
interface Oracle {
  readonly stats: ReadonlyArray<Readonly<Record<"fsum" | "fmean" | "median" | "pvariance" | "pstdev", number>> & { readonly values: ReadonlyArray<number> }>
  readonly forecasts: ReadonlyArray<{
    readonly matchup: Simulation.MatchupInput
    readonly simulations: number
    readonly forecast: Simulation.Forecast
    readonly ranged: Readonly<Record<string, unknown>>
    readonly actions: ReadonlyArray<Action>
    readonly ranked: ReadonlyArray<Action>
    readonly pickups: ReadonlyArray<Simulation.PickupChance>
  }>
}

const oracle = JSON.parse(readFileSync(new URL("./Simulation.fixture.json", import.meta.url), "utf8")) as Oracle

/** Where two JSON values part, numbers within a relative 1e-9 (a last-place libm difference), strings exact. */
const parted = (left: unknown, right: unknown, path = "$"): string | undefined => {
  if (typeof left === "number" && typeof right === "number") {
    return Math.abs(left - right) <= 1e-9 * Math.max(1, Math.abs(left), Math.abs(right)) ? undefined : `${path}: ${left} vs ${right}`
  }
  if (Array.isArray(left) && Array.isArray(right)) {
    if (left.length !== right.length) return `${path}: length ${left.length} vs ${right.length}`
    for (const [i, item] of left.entries()) {
      const found = parted(item, right[i], `${path}[${i}]`)
      if (found !== undefined) return found
    }
    return undefined
  }
  if (typeof left === "object" && left !== null && typeof right === "object" && right !== null) {
    const keys = new Set([...Object.keys(left), ...Object.keys(right)])
    for (const key of keys) {
      const found = parted((left as Record<string, unknown>)[key], (right as Record<string, unknown>)[key], `${path}.${key}`)
      if (found !== undefined) return found
    }
    return undefined
  }
  return Object.is(left, right) ? undefined : `${path}: ${JSON.stringify(left)} vs ${JSON.stringify(right)}`
}

const differs = (ours: unknown, python: unknown) => parted(JSON.parse(JSON.stringify(ours)), python)

/** The fields a points week's forecast carries; Python's has the categories week's too, all empty here. */
const pointsFields = ({ win, margin, simulations, moves, best_move, categories, provisional, ranges }: Simulation.Forecast) => ({
  win,
  margin,
  simulations,
  moves,
  best_move,
  categories,
  provisional,
  ranges,
})

describe("Stats, as CPython computes them", () => {
  for (const [i, row] of oracle.stats.entries()) {
    it(`case ${i}`, () => {
      assert.strictEqual(Stats.fsum(row.values), row.fsum)
      assert.strictEqual(Stats.fmean(row.values), row.fmean)
      assert.strictEqual(Stats.median(row.values), row.median)
      assert.strictEqual(Stats.pvariance(row.values), row.pvariance)
      assert.strictEqual(Stats.pstdev(row.values), row.pstdev)
    })
  }

  it("refuses an empty list as Python raises", () => {
    assert.throws(() => Stats.fmean([]))
    assert.throws(() => Stats.median([]))
    assert.throws(() => Stats.pvariance([]))
    assert.throws(() => Stats.pstdev([]))
    assert.strictEqual(Stats.fsum([]), 0)
  })

  it("divides and roots exact integers as Python does", () => {
    assert.strictEqual(Stats.ratio(-1n, 3n), -1 / 3)
    assert.strictEqual(Stats.ratio(0n, 5n), 0)
    assert.deepStrictEqual([0n, 1n, 10n ** 20n, 10n ** 20n - 1n].map(Stats.isqrt), [0n, 1n, 10n ** 10n, 10n ** 10n - 1n])
  })

  it("carries an infinity or a nan through a sum", () => {
    assert.strictEqual(Stats.fsum([1, Infinity, 2]), Infinity)
    assert.isNaN(Stats.fsum([Infinity, -Infinity]))
    assert.strictEqual(Stats.pstdev([4, 4, 4]), 0)
  })
})

describe("the forecast, as the Python app plays it", () => {
  for (const [i, { matchup, simulations, forecast, ranged, actions, ranked, pickups }] of oracle.forecasts.entries()) {
    const played = Forecasting.simulate(matchup, simulations)

    it(`matchup ${i}: the same chance, margin, moves and ranges`, () => {
      assert.isUndefined(differs(pointsFields(played), pointsFields(forecast)))
    })

    it(`matchup ${i}: the same free agents ranged`, () => {
      assert.isUndefined(differs(Forecasting.ranged(matchup, simulations), ranged))
    })

    it(`matchup ${i}: the to-do list ranked the same`, () => {
      assert.isUndefined(differs(Forecasting.ranked(actions, played, matchup), ranked))
      assert.isUndefined(differs(Forecasting.pickupChances(played, matchup), pickups))
    })
  }

  it("ranks no list where the competition has none", () => {
    const { matchup, forecast } = oracle.forecasts[0]!
    assert.isNull(Forecasting.ranked(null, forecast, matchup))
  })
})

const action = (fields: Partial<Action>): Action => ({
  kind: "lineup",
  urgency: "soon",
  key: "",
  title: "",
  reason: "",
  when: "",
  deadline: null,
  player_id: "",
  replaces: "",
  drop: "",
  pickup: null,
  claim: null,
  win_change: null,
  swings: [],
  costs: [],
  day: null,
  evidence: [],
  players: [],
  verdict: null,
  stale: false,
  mark: { hidden: null, snoozed_until: null, resurfaced: false },
  gain: null,
  ranges: null,
  chance: null,
  fingerprint: "",
  ...fields,
})

describe("a move priced at a loss", () => {
  const range = (median: number, floor = median - 2, ceiling = median + 2) => ({ floor, median, ceiling, games: 1, unit: "" })
  const pick = Simulation.outcomes({ player_id: "9", name: "Pick", projection: 1, samples: [1] })
  const starter = Simulation.outcomes({ player_id: "2", name: "Starter", projection: 1, samples: [1] })
  const matchup = Simulation.matchupInput({
    mine: [starter],
    theirs: [],
    moves: [{ key: "m", title: "Start Pick over Starter", out: ["2"], into: [pick], made: false }],
  })
  const forecast = (win: number, withMove: number): Simulation.Forecast => ({
    win,
    margin: { low: 0, median: 0, high: 0 },
    simulations: 1,
    moves: { m: withMove },
    best_move: "",
    categories: {},
    provisional: false,
    ranges: { "9": range(4, 0, 12), "2": range(5, 3, 7) },
  })

  it("keeps a keeper's add as depth, the start dropped from it", () => {
    const add = action({ kind: "waiver", key: "add", title: "Add Pick", reason: "A keeper. Starts.", player_id: "9", replaces: "2", pickup: "keeper" })
    const [found] = Forecasting.ranked([add], forecast(0.5, 0.45), matchup)!
    assert.strictEqual(found!.key, "add:depth")
    assert.strictEqual(found!.title, "Add Pick, keep starting Starter")
    assert.strictEqual(found!.reason, "A keeper. Depth, not a start: starting him over Starter prices at -5.0% to win.")
    assert.strictEqual(found!.urgency, "later")
    assert.isNull(found!.win_change)
  })

  it("names a keeper's depth add by its title where it has no key", () => {
    const add = action({ kind: "waiver", title: "Add Pick", reason: "A keeper.", player_id: "9", replaces: "2", pickup: "keeper" })
    const [found] = Forecasting.ranked([add], forecast(0.5, 0.45), matchup)!
    assert.strictEqual(found!.key, "Add Pick:depth")
    assert.isTrue(Forecasting.losing({ ...add, win_change: -0.01 }))
    assert.isFalse(Forecasting.losing(add))
  })

  it("drops any other move it prices at a loss", () => {
    assert.deepStrictEqual(Forecasting.ranked([action({ player_id: "9", replaces: "2" })], forecast(0.5, 0.45), matchup), [])
  })

  it("turns a start the odds pick over the higher median, and says why", () => {
    const [found] = Forecasting.ranked([action({ player_id: "9", replaces: "2", reason: "Median." })], forecast(0.3, 0.32), matchup)!
    assert.strictEqual(found!.ranges?.stance, "chase")
    assert.strictEqual(found!.reason, "Behind: start Pick for the higher ceiling")
  })

  it("protects a floor ahead, naming a start the matchup has no name for as him", () => {
    const ahead = { ...forecast(0.8, 0.82), ranges: { "9": range(4, 4, 6), "2": range(5, 2, 7) } }
    const nameless = { ...matchup, moves: [] }
    const [found] = Forecasting.ranked([action({ player_id: "9", replaces: "2", reason: "Median." })], ahead, nameless)!

    assert.strictEqual(found!.ranges?.stance, null)
    const [turned] = Forecasting.ranked([action({ player_id: "9", replaces: "2", win_change: 0.02 })], ahead, nameless)!
    assert.strictEqual(turned!.reason, "Ahead: start him for the higher floor")
    assert.strictEqual(Forecasting.signedPercent(0.025), "+2.5%")
  })

  it("plays an empty week as even, with no weeks to read a margin from", () => {
    const empty = Forecasting.simulate(Simulation.matchupInput({ mine: [], theirs: [] }), 0)
    assert.deepStrictEqual([empty.win, empty.margin], [0.5, { low: 0, median: 0, high: 0 }])
  })

  it("adds the best single move as a row of its own where the list lacks it", () => {
    const best = { ...forecast(0.5, 0.52), best_move: "m" }
    const [found] = Forecasting.ranked([], best, matchup)!
    assert.strictEqual(found!.key, "odds:m")
    assert.strictEqual(found!.reason.slice(0, 40), "Best single move for win odds: +2.0%. Pr")
  })
})

describe("a forecast kept across requests", () => {
  it("is the same answer, provisional where the schedule is not final", () => {
    const { matchup } = oracle.forecasts[1]!
    const first = Forecasting.forecastOf(matchup)
    assert.strictEqual(Forecasting.remembered(matchup), first)
    assert.isTrue(Forecasting.forecastOf({ ...matchup, provisional: true }).provisional)
    for (let i = 0; i < Forecasting.REMEMBERED + 1; i++) Forecasting.remembered({ ...matchup, seed: 1000 + i })
    assert.notStrictEqual(Forecasting.remembered(matchup), first)
  })
})
