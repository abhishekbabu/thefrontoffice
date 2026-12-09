import { assert, describe, it } from "@effect/vitest"
import { Effect } from "effect"
import { catalog, fixture, game, instant, pick, player, squad } from "../support/Fpl"
import { blanks, lineup, matches, tieScore } from "./League"
import { roster } from "./Rules"

const saka = player({ id: 1, team: "ARS" })
const salah = player({ id: 2, team: "LIV", position: "FWD" })
const kane = player({ id: 3, team: "BAY" })
const team = roster(squad([pick(1, 1), pick(2, 2), pick(3, 3)]), catalog(saka, salah, kane))
const bench = roster(squad([pick(2, 12)]), catalog(salah))

const week = [
  fixture(5, "CHE", "MCI", { homeDifficulty: 4, awayDifficulty: 2 }),
  fixture(5, "ARS", "LIV", { kickoff: instant("2026-09-12T14:00:00Z"), started: true, homeScore: 1, homeDifficulty: 2, awayDifficulty: 3 }),
  fixture(5, "LIV", "ARS", { kickoff: instant("2026-09-10T19:00:00Z"), homeDifficulty: 5, awayDifficulty: 5 }),
]

describe("a gameweek's real matches", () => {
  it.effect("lists them by kickoff, those without one last, with each side's difficulty and whose players are in them", () =>
    Effect.gen(function* () {
      const found = yield* matches(5, team, bench).pipe(Effect.provide(game({ fixtures: () => Effect.succeed(week) })))

      assert.deepStrictEqual(found.map((m) => [m.label, m.home, m.tone]), [
        ["Thu 10 Sep, 19:00", "LIV", "warning"],
        ["Sat 12 Sep, 14:00", "ARS", "neutral"],
        ["TBC", "CHE", "warning"],
      ])
      assert.deepStrictEqual([found[1]?.home_score, found[1]?.away_score, found[0]?.home_score], [1, 0, null])
      assert.deepStrictEqual(found[1]?.yours.map((p) => p.detail), ["MID · ARS", "FWD · LIV"])
      assert.deepStrictEqual(found[1]?.theirs.map((p) => p.detail), ["FWD · LIV · bench"])
      assert.deepStrictEqual(found[2]?.yours, [])
      assert.deepStrictEqual((yield* matches(5).pipe(Effect.provide(game({ fixtures: () => Effect.succeed(week) }))))[0]?.yours, [])
    }))

  it.effect("lists your starters' matches hardest first, a blank leading, and nothing without a squad", () =>
    Effect.gen(function* () {
      const runs = yield* lineup(5, team).pipe(Effect.provide(game({ fixtures: () => Effect.succeed(week) })))

      assert.deepStrictEqual(runs.map((r) => [r.player, r.flags]), [
        ["P3", ["blank GW5"]],
        ["P2", []],
        ["P1", []],
      ])
      assert.deepStrictEqual(yield* lineup(5, null).pipe(Effect.provide(game())), [])
    }))

  it.effect("names the clubs with no match, and none for a gameweek with no matches", () =>
    Effect.gen(function* () {
      const clubs = new Map(["MCI", "ARS", "BAY", "LIV", "CHE"].map((c) => [c, { shortName: c, name: c, code: 0 }]))
      const found = yield* matches(5).pipe(Effect.provide(game({ fixtures: () => Effect.succeed(week) })))
      const layer = game({ clubs: Effect.succeed(clubs) })

      assert.deepStrictEqual(yield* blanks(found).pipe(Effect.provide(layer)), ["BAY"])
      assert.deepStrictEqual(yield* blanks([]).pipe(Effect.provide(layer)), [])
    }))

  it("scores a tie only once its gameweek has been played", () => {
    const tie = { opponentEntry: 8, opponentName: "x", myPoints: 3, opponentPoints: 4 }
    assert.deepStrictEqual(tieScore(tie, true), [3, 4])
    assert.isNull(tieScore(tie, false))
    assert.isNull(tieScore(null, true))
  })
})
