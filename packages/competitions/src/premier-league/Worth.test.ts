import { assert, describe, it } from "@effect/vitest"
import { Fpl, FplError } from "@fo/platforms"
import { Effect } from "effect"
import { catalog, fixture, game, gameweek, player, stat } from "../support/Fpl"
import { NO_STRENGTH } from "./CleanSheets"
import * as Worth from "./Worth"

const week = (...fixtures: ReadonlyArray<Fpl.Fixture>) => {
  const byClub = new Map<string, Array<Fpl.Opponent>>()
  for (const f of fixtures) {
    for (const club of [f.home, f.away]) byClub.set(club, [...(byClub.get(club) ?? []), Fpl.opponentOf(f, club)!])
  }
  return byClub
}

const noRun = Worth.record(1, [])

describe("an FPL player's worth", () => {
  it("sums his window's results, his minutes a match only where his club played", () => {
    const run = Worth.record(7, [
      new Map([[7, stat({ points: 6, minutes: 90, matches: 1, bonus: 2, defending: 2 })]]),
      new Map([[8, stat({ points: 9 })]]),
      new Map([[7, stat({ points: 1, minutes: 0, matches: 0 })]]),
    ])

    assert.deepStrictEqual(run, { points: 7, matches: 1, minutes: 90, bonus: 2, defending: 2, perMatch: [90] })
  })

  it("settles recent form toward the season, and reads either alone where the other is missing", () => {
    const run = { ...noRun, points: 20, matches: 2 }
    assert.strictEqual(Worth.settled(player({ id: 1, totalPoints: 50 }), run, 10), (20 + 5 * 5) / (2 + 5))
    assert.strictEqual(Worth.settled(player({ id: 1 }), run, 0), 10)
    assert.strictEqual(Worth.settled(player({ id: 1, totalPoints: 30 }), noRun, 10), 3)
    assert.isNull(Worth.settled(player({ id: 1 }), noRun, 0))
  })

  it("scales a match by its difficulty, an unrated one as average, and reads a doubt and a recovery", () => {
    assert.strictEqual(Worth.difficulty(2), 1.1)
    assert.strictEqual(Worth.difficulty(0), 1)
    assert.strictEqual(Worth.availability(player({ id: 1, status: "i" })), 0)
    assert.strictEqual(Worth.availability(player({ id: 1, chanceOfPlaying: 50 })), 0.5)
    assert.strictEqual(Worth.availability(player({ id: 1 })), 1)
    assert.strictEqual(Worth.recovered(player({ id: 1 }), 0.5, 1), 0.75)
    assert.strictEqual(Worth.recovered(player({ id: 1, status: "u" }), 0.5, 1), 0)
    assert.isTrue(Worth.projected(player({ id: 1, expectedPoints: 5, form: 4 })))
    assert.isFalse(Worth.projected(player({ id: 1, expectedPoints: 4, form: 4 })))
  })

  it("reads no underlying numbers for a player with no minutes, and his projection alone then", () => {
    const fresh = player({ id: 1, expectedPoints: 4, form: 4 })
    const worth = Worth.value(fresh, noRun, [week(fixture(1, "ARS", "LIV"))], 0, NO_STRENGTH)

    assert.isNull(worth.underlying)
    assert.isNull(worth.form)
    assert.strictEqual(worth.week, 4)
    assert.strictEqual(Worth.perMatch(worth), 4)
  })

  it("weighs a blank as nothing, a double twice, and a player gone at nought every week", () => {
    const regular = player({ id: 1, minutes: 900, totalPoints: 50, expectedPoints: 6, form: 5, expectedGoals: 3 })
    const schedule = [week(fixture(1, "ARS", "LIV"), fixture(1, "CHE", "ARS")), week(fixture(2, "LIV", "CHE"))]
    const worth = Worth.value(regular, { ...noRun, matches: 2, minutes: 180, points: 12, perMatch: [90, 90, 90] }, schedule, 10, NO_STRENGTH)
    const gone = Worth.value({ ...regular, status: "u", chanceOfPlaying: 0 }, noRun, schedule, 10, NO_STRENGTH)

    assert.strictEqual(worth.fixtures.length, 2)
    assert.strictEqual(worth.weeks[1], 0)
    assert.strictEqual(worth.usage, 1.1)
    assert.isAbove(worth.week, 0)
    assert.strictEqual(worth.horizon, worth.week)
    assert.deepStrictEqual(gone.weeks, [0, 0])
    assert.isNull(Worth.perMatch(gone))
    assert.isNull(Worth.perMatch(Worth.value(regular, noRun, [], 10, NO_STRENGTH)))
    assert.strictEqual(Worth.value(regular, noRun, [], 10, NO_STRENGTH).week, 0)
  })

  it("reads a valuation as a function of a player, nought for one it does not know", () => {
    const known = player({ id: 1, expectedPoints: 4, form: 4 })
    const value = Worth.valuation(catalog(known), new Map(), new Map([[1, [fixture(1, "ARS", "LIV")]]]), 0)

    assert.strictEqual(value(known), 4)
    assert.strictEqual(value.horizon(known), 4)
    assert.strictEqual(value(player({ id: 2 })), 0)
    assert.strictEqual(value.horizon(player({ id: 2 })), 0)
    assert.isUndefined(value.of(player({ id: 2 })))
    assert.deepStrictEqual([...value.weeks.keys()], [1])
  })

  it("values on projections alone where the results will not load, and on difficulty without the season", () =>
    Effect.gen(function* () {
      const failing = Effect.fail(new FplError({ detail: "down" }))
      const value = yield* Worth.gather(gameweek(3, "2026-09-01T10:00:00Z")).pipe(
        Effect.provide(
          game({
            gameweeks: Effect.succeed([
              gameweek(1, "2026-08-15T10:00:00Z", { finished: true }),
              gameweek(2, "2026-08-22T10:00:00Z", { finished: true }),
              gameweek(3, "2026-09-01T10:00:00Z"),
            ]),
            results: () => failing,
            seasonFixtures: failing,
            players: Effect.succeed(catalog(player({ id: 1, expectedPoints: 5, form: 5 }))),
            fixtures: (gw) => Effect.succeed([fixture(gw, "ARS", "LIV")]),
          }),
        ),
      )
      const before = yield* Worth.gather(gameweek(1, "2026-08-15T10:00:00Z")).pipe(
        Effect.provide(game({ players: Effect.succeed(catalog(player({ id: 1 }))) })),
      )

      assert.strictEqual(value(player({ id: 1 })), 5)
      assert.deepStrictEqual([...value.weeks.keys()], [3])
      assert.deepStrictEqual([...before.weeks.keys()], [1])
    }))
})
