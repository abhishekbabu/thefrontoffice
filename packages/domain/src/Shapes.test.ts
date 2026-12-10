import { assert, describe, it } from "@effect/vitest"
import * as Shapes from "./Shapes"
import * as Trend from "./Trend"

describe("the week's, the grid's and the slate's models, built with Python's defaults", () => {
  it("fills every field a provider leaves out, and keeps every one it names", () => {
    assert.deepStrictEqual(Shapes.gridStrength({ rank: 2, scale: 5 }), { position: "", rank: 2, scale: 5, detail: "", tone: "neutral" })
    const strength = { position: "GKP", rank: 1, scale: 5, detail: "d", tone: "good" } as const
    assert.deepStrictEqual(Shapes.gridStrength(strength), strength)
    assert.deepStrictEqual(Shapes.gridGame({ opponent: "LIV", home: true }).strength, [])
    const period = { key: "1", label: "GW1", title: "t", mark: "m", off: true, yours: 1, theirs: 2, open: 3, fits: ["a"], facing: "f", against: { a: 1 } }
    assert.deepStrictEqual(Shapes.gridPeriod(period), period)
    assert.deepStrictEqual(Shapes.gridPeriod({ key: "1", label: "GW1" }).against, {})
    const row = { club: "ARS", yours: 1, theirs: 2, games: [], figures: { a: 1 }, run: null }
    assert.deepStrictEqual(Shapes.gridRow(row), row)
    assert.deepStrictEqual(Shapes.gridRow({ club: "ARS", games: [] }).yours, 0)
    const grid = { period: "gameweek", periods: [], rows: [], figures: [], positions: ["a"], groups: [], numbered: true, idle: "blank", note: "n" }
    assert.deepStrictEqual(Shapes.scheduleGrid(grid), grid)
    assert.deepStrictEqual(Shapes.scheduleGrid({ period: "week" }).idle, "")
  })

  it("builds rows and sides whole", () => {
    const spot = {
      player_id: "1",
      slot: "s",
      player: "p",
      mark: "C",
      detail: "d",
      value: "v",
      tone: "good",
      today: "t",
      idle: true,
      kickoff: "k",
      scoring: "live",
      scored: "3",
      projection: "2.0",
      games_left: 1,
      line: [],
      as_of: "a",
      range: null,
    } as const
    assert.deepStrictEqual(Shapes.spot(spot), spot)
    assert.deepStrictEqual(Shapes.spot({ player: "p", detail: "d", value: "v" }).games_left, null)
    const side = { name: "n", record: "r", detail: "d", points: "p", lineup: [], bench: [], open_spots: 1, reserve: [], starts_left: 2 }
    assert.deepStrictEqual(Shapes.side(side), side)
    assert.deepStrictEqual(Shapes.side({ name: "n" }).starts_left, null)
    assert.deepStrictEqual(Shapes.summary().weeks, null)
    const match = { label: "l", home: "a", away: "b", detail: "d", tone: "warning", home_score: 1, away_score: 2, kickoff: "k", yours: [], theirs: [] } as const
    assert.deepStrictEqual(Shapes.match(match), match)
    const slate = { games: [], byes: ["x"], note: "n", lineup: [], days: [] }
    assert.deepStrictEqual(Shapes.slate(slate), slate)
    assert.deepStrictEqual(Shapes.slate().byes, [])
    assert.deepStrictEqual(Shapes.fixtureRun({ player_id: "1", player: "p", detail: "d", weeks: [], flags: ["f"] }).flags, ["f"])
    assert.deepStrictEqual(Shapes.fixtureRun({ player_id: "1", player: "p", detail: "d", weeks: [] }).flags, [])
  })

  it("settles a points week won, lost or drawn by its margin, rounded as Python rounds", () => {
    assert.deepStrictEqual([Shapes.onPoints(50.004, 40).outcome, Shapes.onPoints(50.004, 40).margin], ["won", 10])
    assert.strictEqual(Shapes.onPoints(40, 50).outcome, "lost")
    assert.strictEqual(Shapes.onPoints(40, 40).outcome, "drawn")
  })
})

describe("which way a share moved", () => {
  const up = Trend.opportunity("Min", 80, 50, { step: 15, least: 60 })
  const down = Trend.opportunity("Min", 30, 60, { step: 15 })

  it("moves a share only past its step and a sixth of the season, a rise only where it reaches a role", () => {
    assert.deepStrictEqual([up.way, down.way], ["up", "down"])
    assert.strictEqual(Trend.opportunity("Min", 55, 40, { step: 15, least: 60 }).way, "flat")
    assert.strictEqual(Trend.opportunity("Min", 52, 50, { step: 1 }).way, "flat")
    assert.deepStrictEqual([up.percent, up.run], [false, []])
    assert.isTrue(Trend.opportunity("%", 0.5, 0.2, { step: 0.1, run: [0.1], percent: true }).percent)
  })

  it("reads a breakout off two shares rising together over two games, playing time held", () => {
    const xgi = Trend.opportunity("xGI", 0.6, 0.3, { step: 0.1 })
    assert.isTrue(Trend.gated([]))
    assert.isFalse(Trend.rising([down, xgi]))
    assert.isTrue(Trend.breakout([up, xgi], 2))
    assert.isFalse(Trend.breakout([up, xgi], 1))
    assert.isFalse(Trend.breakout([up], 3))
  })

  it("caps each share's lift, reads a season of nothing as the cap, and nothing as no lift", () => {
    assert.strictEqual(Trend.lift([]), 0)
    assert.strictEqual(Trend.lift([Trend.opportunity("a", 5, 0, { step: 1 })]), Trend.LIFT_CAP)
    assert.strictEqual(Trend.lift([Trend.opportunity("a", 0, 0, { step: 1 })]), 0)
    assert.strictEqual(Trend.lift([Trend.opportunity("a", 100, 1, { step: 1 }), Trend.opportunity("b", 1, 2, { step: 1 })]), 0.75)
  })

  it("names a new starter only after enough games off the bench", () => {
    assert.isTrue(Trend.newStarter([false, false, true, true], 2))
    assert.isFalse(Trend.newStarter([false, true, true], 2))
    assert.isFalse(Trend.newStarter([true, true, true, true], 2))
    assert.isFalse(Trend.newStarter([false, false, true], 0))
    assert.isFalse(Trend.newStarter([true], 2))
  })

  it("reads a trend's flags off its measures, and where its starts came from only where it has some", () => {
    const plain = Trend.trend({ player_id: "1", name: "n", held: "free", games: 2, measures: [up] })
    const started = Trend.trend({
      player_id: "1",
      name: "n",
      held: "mine",
      games: 1,
      measures: [up],
      position: "MID",
      team: "ARS",
      status: "D",
      starts: [false, false, true],
      start_source: "inferred",
    })
    assert.deepStrictEqual([plain.start_source, plain.position, plain.reason, plain.rising], [null, "", null, true])
    assert.deepStrictEqual([started.start_source, started.new_starter], ["inferred", true])
    assert.strictEqual(Trend.trend({ player_id: "1", name: "n", held: "free", games: 1, measures: [], starts: [true] }).start_source, "reported")
  })
})
