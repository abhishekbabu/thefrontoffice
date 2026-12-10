import { assert, describe, it } from "@effect/vitest"
import { NotFoundError, Played, Simulation, type KeptForecast, type KeptMarketCall, Make, Shapes } from "@fo/domain"
import { DateTime, Effect, Option } from "effect"
import { TestClock } from "effect/testing"
import * as Accuracy from "./Accuracy"
import * as Luck from "./Luck"
import { memory } from "./support/Stores"

const score = (team_id: string, opponent: string, points: number | null, categories: Readonly<Record<string, number>> = {}) =>
  Played.teamScore({ team_id, opponent, points, categories })

const week = (n: number, scores: ReadonlyArray<Played.TeamScore>, fields: Partial<Played.PlayedWeek> = {}): Played.PlayedWeek => ({
  week: n,
  scores,
  best: null,
  healthy: null,
  ...fields,
})

const results = (fields: Partial<Played.SeasonResults>): Played.SeasonResults => ({
  mine: "a",
  names: new Map([
    ["a", "Alpha"],
    ["b", "beta"],
    ["c", "Gamma"],
  ]),
  weeks: [],
  categories: [],
  lineups: null,
  unit: "pts",
  median: false,
  missed: null,
  ...fields,
})

const benched = (w: number, player: string, lost: number, armband = false) => ({
  week: w,
  player_id: player,
  player,
  lost,
  times: 1,
  day: null,
  armband,
  inferred: false,
})

describe("luck over a points season", () => {
  it("reads records against all-play, the median as a second game, and lineups against the best", () => {
    const found = Luck.seasonLuck(
      results({
        median: true,
        weeks: [
          week(1, [score("a", "b", 50), score("b", "a", 60), score("c", "", 70)]),
          week(2, [score("a", "b", 80), score("b", "a", 40), score("c", "", null)]),
        ],
        lineups: [
          { week: 1, scored: 50, best: 65, benched: [benched(1, "x", 10), benched(1, "y", 5, true)], inferred: true },
          { week: 2, scored: 80, best: 80, benched: [benched(2, "x", 3)], inferred: false },
          { week: 1, scored: 0, best: 0, benched: [benched(1, "x", 2)], inferred: false },
        ],
      }),
    )
    assert.deepStrictEqual(found.teams.map((t) => [t.team_id, t.record, t.luck]), [
      ["b", { wins: 1, losses: 2, ties: 1 }, 0.5],
      ["a", { wins: 2, losses: 2, ties: 0 }, 0],
      ["c", null, null],
    ])
    assert.strictEqual(found.fortune, "even")
    assert.deepStrictEqual(found.lineup, { unit: "pts", scored: 130, best: 145, share: 0.8966, categories: null })
    assert.deepStrictEqual(found.benched.map((b) => [b.week, b.player, b.lost, b.times]), [[1, "x", 12, 2], [1, "y", 5, 1], [2, "x", 3, 1]])
    assert.deepStrictEqual(found.costs.map((c) => [c.week, c.was, c.could, c.inferred]), [[1, "loss", "win", true]])
    assert.deepStrictEqual([found.weeks, found.through, found.injuries], [2, 2, null])
    assert.deepStrictEqual([Luck.fortune(-0.5), Luck.fortune(0.1)], ["unlucky", "even"])
    assert.isNull(Luck.seasonLuck(results({})).through)
  })

  it("reads a categories season by the categories each side wins, fewer turnovers winning", () => {
    const categories = [
      { name: "PTS", fewer_wins: false },
      { name: "TO", fewer_wins: true },
      { name: "AST", fewer_wins: false },
    ]
    const mine = score("a", "b", null, { PTS: 100, TO: 10, AST: 5 })
    const theirs = score("b", "a", null, { PTS: 90, TO: 12, AST: 9 })
    const best = score("a", "b", null, { PTS: 100, TO: 10, AST: 12 })
    const healthy = score("a", "b", null, { PTS: 80, TO: 10, AST: 12 })
    const found = Luck.seasonLuck(
      results({
        categories,
        weeks: [week(1, [mine, theirs], { best, healthy }), week(2, [mine, score("b", "a", null)])],
        lineups: [{ week: 1, scored: 3, best: 4, benched: [], inferred: false }],
        unit: "starts",
        missed: [
          { week: 1, player_id: "p", player: "Pat", missed: 2, started: 1, lost: 0 },
          { week: 2, player_id: "p", player: "Pat", missed: 1, started: 1, lost: 0 },
          { week: 2, player_id: "q", player: "Quin", missed: 0, started: 0, lost: 0 },
        ],
      }),
    )
    assert.deepStrictEqual(found.teams.find((t) => t.mine)?.record, { wins: 1, losses: 0, ties: 0 })
    assert.strictEqual(found.lineup?.categories, 1)
    assert.deepStrictEqual(found.costs[0]?.categories, ["AST"])
    assert.deepStrictEqual(found.injuries?.absences, [{ player_id: "p", player: "Pat", missed: 3, started: 2, lost: null }])
    assert.deepStrictEqual([found.injuries?.unit, found.injuries?.lost, found.injuries?.flipped.length], ["cats", 0, 0])
    assert.isNull(Luck.injuryCost(results({ missed: [], weeks: [] })))
    assert.deepStrictEqual(Luck.absences([{ week: 1, player_id: "p", player: "Pat", missed: 1, started: 1, lost: 2.5 }], true)[0]?.lost, 2.5)
    assert.strictEqual(Luck.medianResults(week(1, [score("a", "", null)])).size, 0)
  })
})

const forecast = (w: number, win: number, fields: Partial<KeptForecast> = {}): KeptForecast => ({
  week: w,
  win,
  categories: {},
  at: `2026-11-0${w}T00:00:00Z`,
  result: null,
  category_results: {},
  begun: false,
  replayed: false,
  ...fields,
})

describe("how good the calls have been", () => {
  it("buckets chances, reads drift, and grades streamers and price calls", () => {
    const cal = Accuracy.calibration([[0.95, 0], [0.92, 0], [0.1, 1], [1.0, 1]])
    assert.deepStrictEqual(cal.buckets.map((b) => [b.low, b.matchups, b.drift]), [[0.1, 1, "low"], [0.9, 3, "high"]])
    assert.strictEqual(Accuracy.calibration([]).drift, null)
    assert.deepStrictEqual(Accuracy.weekHistory([forecast(1, 0.5, { begun: true }), forecast(2, 0.6)], [forecast(1, 0.4, { replayed: true }), forecast(3, 0.7)]).map((f) => [f.week, f.win]), [[1, 0.4], [2, 0.6], [3, 0.7]])
    const settledWeek = Accuracy.settled(forecast(1, 0.5, { categories: { PTS: 0.6 } }), Shapes.onPoints(3, 1), [
      { name: "PTS", mine: "", theirs: "", lead: "mine", win: null },
      { name: "REB", mine: "", theirs: "", lead: "theirs", win: null },
    ])
    assert.deepStrictEqual([settledWeek.result, settledWeek.category_results], [1, { PTS: 1 }])
    assert.strictEqual(Accuracy.calibrateCategories([settledWeek])?.matchups, 1)
    assert.isNull(Accuracy.calibrateCategories([forecast(1, 0.5)]))

    const streamer = (swings: ReadonlyArray<string>, w: number | null) => ({
      key: "k", kind: "waiver" as const, title: "Add", reason: "", verdict: null, win_change: null, pickup: "streamer" as const, swings,
      into: [], out: [], suggested_at: "2026-11-01T00:00:00Z", made_at: "2026-11-02T00:00:00Z", week: w, outcome: [],
    })
    const graded = Accuracy.gradeStreamers(
      [streamer([], 1), streamer(["PTS"], 1), streamer([], 2), streamer([], null), { ...streamer([], 1), pickup: "keeper" as const }],
      [{ ...settledWeek, result: 1 }],
    )
    assert.deepStrictEqual(graded.map((g) => g.hit), [true, true, null, null])
    const call = (c: KeptMarketCall["call"], later: number | null): KeptMarketCall => ({ player_id: "1", player: "One", call: c, then: 5, measure: "pts", at: "2026-11-01T00:00:00Z", later })
    assert.deepStrictEqual(Accuracy.gradeMarket([call("sell_high", 3), call("buy_low", 3), call("hold", 3), call("buy_low", null)]).map((g) => [g.title, g.hit]), [["Sell One", true], ["Buy One", false], ["Buy One", null]])
    assert.deepStrictEqual(Accuracy.grades([...graded]).map((g) => [g.kind, g.made, g.graded, g.hits]), [["streamer", 4, 2, 2]])
    assert.deepStrictEqual(Accuracy.missAndLean([[2, 0]]), [2, 0])
    const errors = Accuracy.projectionErrors("xP", [
      { player_id: "1", player: "One", position: "MID", week: 1, projected: 4, scored: 6 },
      { player_id: "2", player: "Two", position: "", week: 1, projected: 5, scored: 4 },
      { player_id: "2", player: "Two", position: "", week: 2, projected: 0, scored: 4 },
    ])
    assert.deepStrictEqual([errors.games, errors.positions.map((p) => p.label), errors.players.map((p) => p.label)], [2, ["MID"], ["One", "Two"]])
  })

  const sources = (stores: ReturnType<typeof memory>["stores"], fields: Partial<Accuracy.Sources> = {}): Accuracy.Sources => ({
    key: "k",
    stores,
    forecasts: Option.some({
      matchup: () => Effect.succeedNone,
      playedWeeks: () => Effect.succeed([2, 3]),
      playedMatchups: (_league, w) =>
        Effect.succeed([
          {
            week: w,
            matchup: Simulation.matchupInput({ mine: [Simulation.outcomes({ player_id: "1", name: "One", projection: 3, samples: [1, 5] })], theirs: [], seed: w }),
            mine: 3,
            theirs: 1,
            categories: {},
            yours: true,
          },
        ]),
    }),
    weekOf: Option.some((_league, w) =>
      w === 1 ? Effect.fail(new NotFoundError({ detail: "gone" })) : Effect.succeed({ result: w === 2 ? Shapes.onPoints(2, 1) : null, categories: [] }),
    ),
    projections: Option.some(() => Effect.succeed(["xP", []] as const)),
    market: (_league, id) => (id === "9" ? Effect.fail(new NotFoundError({ detail: "gone" })) : Effect.succeed(id === "1" ? { call: "hold" as const, recent: 2, season: 1, prior: null, inflated: false, measure: "pts", trend: "flat" as const, strong: false, trading: true, label: "", reasons: "" } : null)),
    ...fields,
  })

  it.effect("settles, replays and grades what is kept, keeping it where it may and logging where it may not", () =>
    Effect.gen(function* () {
      yield* TestClock.setTime(DateTime.toEpochMillis(DateTime.makeUnsafe("2026-12-10T00:00:00Z")))
      const call = (player_id: string): KeptMarketCall => ({ player_id, player: player_id, call: "sell_high", then: 5, measure: "pts", at: "2026-10-01T00:00:00Z", later: null })
      const initial = { "forecasts:k:1": [forecast(1, 0.5), forecast(2, 0.6), forecast(3, 0.4)], "market:k:1": [call("1"), call("2"), call("9")] }
      const owned = memory(initial)
      const found = yield* Accuracy.accuracy(sources(owned.stores), "1")
      assert.deepStrictEqual(found.history.map((f) => [f.week, f.result]), [[3, null], [2, 1], [1, null]])
      assert.strictEqual(found.replayed?.matchups, 2)
      assert.strictEqual(found.since, "2026-10-01T00:00:00Z")
      assert.deepStrictEqual(found.calls.map((c) => c.hit), [true, null, null])
      assert.isTrue(owned.kept.has("hindcasts:k:1"))
      assert.strictEqual(found.pooled_leagues, 0)

      const refused = memory(initial, true)
      const again = yield* Accuracy.accuracy(sources(refused.stores, { weekOf: Option.none(), projections: Option.some(() => Effect.fail(new NotFoundError({ detail: "x" }))) }), "1")
      assert.isNull(again.projections)
      assert.isFalse(refused.kept.has("hindcasts:k:1"))

      const pooled = memory({ "forecasts:k:2": [forecast(1, 0.5, { result: 1 }), forecast(2, 0.5, { result: 0 })], "forecasts:k:1": [forecast(1, 0.5, { result: 1 })] })
      const thin = yield* Accuracy.accuracy(sources(pooled.stores, { forecasts: Option.map(sources(pooled.stores).forecasts, (port) => ({ ...port, playedWeeks: () => Effect.succeed([]) })) }), "1")
      assert.deepStrictEqual([thin.pooled_leagues, thin.pooled?.matchups], [2, 3])

      const none = yield* Accuracy.accuracy(sources(memory().stores, { forecasts: Option.map(sources(memory().stores).forecasts, (port) => ({ ...port, playedWeeks: () => Effect.fail(new NotFoundError({ detail: "x" })), matchup: () => Effect.fail(new NotFoundError({ detail: "y" })) })) }), "1")
      assert.deepStrictEqual([none.weeks?.matchups, none.history], [0, []])
      const classic = yield* Accuracy.accuracy(sources(memory().stores, { forecasts: Option.none(), projections: Option.none() }), "1")
      assert.deepStrictEqual([classic.weeks, classic.since, classic.replayed], [null, null, null])
      assert.strictEqual(Make.stat({ label: "x", value: "y" }).label, "x")
    }))
})
