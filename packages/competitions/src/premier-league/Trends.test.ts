import { assert, describe, it } from "@effect/vitest"
import { FplError } from "@fo/platforms"
import { Effect } from "effect"
import { catalog, fixture, game, gameweek, player, stat } from "../support/Fpl"
import * as Trends from "./Trends"

const week = (minutes: number, involvements = 0, matches = 1) => stat({ minutes, involvements, matches, starts: minutes >= 60 ? 1 : 0 })

describe("an FPL player's usage trend", () => {
  it("reads nobody whose club played none of the recent gameweeks, nobody who never came on, and nothing with no season", () => {
    const saka = player({ id: 1, minutes: 900 })
    assert.isNull(Trends.read(saka, [new Map([[1, week(90, 0, 0)]])], 10, false))
    assert.isNull(Trends.read(saka, [new Map([[1, week(0)]])], 10, false))
    assert.isNull(Trends.read(saka, [new Map([[1, week(90)]])], 0, false))
  })

  it("reads minutes a match for anyone, and xGI per 90 only outfield, past a match's worth of minutes", () => {
    const weeks = [new Map([[1, week(20)]]), new Map([[1, week(90, 0.9)]]), new Map([[1, week(90, 0.45)]]), new Map([[1, week(0, 0, 1)]])]
    const mid = Trends.read(player({ id: 1, minutes: 600, expectedGoalInvolvements: 2, status: "d" }), weeks, 10, true)!
    const keeper = Trends.read(player({ id: 1, minutes: 600, position: "GKP" }), weeks, 10, false)!
    const cameo = Trends.read(player({ id: 1, minutes: 60 }), weeks, 10, false)!

    assert.deepStrictEqual(mid.measures.map((m) => m.label), ["Min", "xGI/90"])
    assert.deepStrictEqual(mid.measures[1]?.run, [0, 0.9, 0.45, 0])
    assert.deepStrictEqual([mid.held, mid.status, mid.games], ["mine", "D", 4])
    assert.deepStrictEqual(keeper.measures.map((m) => m.label), ["Min"])
    assert.deepStrictEqual([keeper.held, keeper.status], ["free", ""])
    assert.deepStrictEqual(cameo.measures.map((m) => m.label), ["Min"])
  })

  it.effect("boards the squad and the market's rises, a rising row's teammate read as its reason", () =>
    Effect.gen(function* () {
      const riser = player({ id: 1, minutes: 30, team: "ARS", starts: 10 })
      const mate = player({ id: 2, minutes: 900, team: "ARS", starts: 10, status: "i", chanceOfPlaying: 0 })
      const lines = (minutes: number) => new Map([[1, week(minutes)], [2, week(0)]])
      const board = yield* Trends.board(new Set([2])).pipe(
        Effect.provide(
          game({
            gameweeks: Effect.succeed([1, 2, 3, 4].map((id) => gameweek(id, "2026-08-15T10:00:00Z", { finished: true }))),
            results: (weeks) => Effect.succeed(new Map(weeks.map((w) => [w, lines(90)]))),
            seasonFixtures: Effect.succeed([fixture(1, "ARS", "LIV", { finished: true }), fixture(2, "ARS", "LIV")]),
            players: Effect.succeed(catalog(riser, mate)),
          }),
        ),
      )
      const down = yield* Trends.board(new Set()).pipe(
        Effect.provide(
          game({
            gameweeks: Effect.succeed([gameweek(1, "2026-08-15T10:00:00Z", { finished: true })]),
            results: (weeks) => Effect.succeed(new Map(weeks.map((w) => [w, lines(90)]))),
            seasonFixtures: Effect.fail(new FplError({ detail: "down" })),
            players: Effect.succeed(catalog(riser)),
          }),
        ),
      )
      const early = yield* Trends.board(new Set()).pipe(Effect.provide(game({ players: Effect.succeed(catalog(riser)) })))

      assert.deepStrictEqual([board.recent, board.season, board.wire_rising], ["last 4 GWs", "season", 1])
      assert.deepStrictEqual(board.trends.map((t) => t.player_id), ["1"])
      assert.deepStrictEqual(down.trends.map((t) => [t.player_id, t.measures[0]?.season]), [["1", 30]])
      assert.deepStrictEqual(early.trends, [])
    }))
})
