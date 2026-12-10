import { assert, describe, it } from "@effect/vitest"
import type { Fpl } from "@fo/platforms"
import { FplError } from "@fo/platforms"
import { Effect } from "effect"
import { catalog, fixture, game, gameweek, instant, player } from "../support/Fpl"
import * as Teammates from "./Teammates"

const game_ = (event: number, opponent: string, home: boolean, minutes: number, points: number): Fpl.PlayerGame => ({
  event,
  opponent,
  home,
  points,
  minutes,
  goals: 0,
  assists: 0,
  cleanSheets: 0,
  goalsConceded: 0,
  saves: 0,
  bonus: 0,
  defensiveContribution: 0,
  expectedGoals: 0,
  expectedAssists: 0,
})

/** ARS's four finished matches, the second gameweek a double: GW1 v LIV, GW2 at CHE and v MCI, GW3 v LIV. */
const season = [
  fixture(3, "ARS", "LIV", { finished: true }),
  fixture(2, "MCI", "ARS", { finished: true, kickoff: instant("2026-08-24T15:00:00Z") }),
  fixture(1, "ARS", "LIV", { finished: true }),
  fixture(2, "CHE", "ARS", { finished: true, kickoff: instant("2026-08-22T15:00:00Z") }),
  fixture(4, "ARS", "LIV"),
  fixture(null, "ARS", "CHE", { finished: true }),
]

describe("whose absence an FPL player's points hang on", () => {
  it("places the season's finished matches in the order played, a double gameweek by its kickoffs", () => {
    const found = Teammates.matches(season)

    assert.deepStrictEqual(found.byRow.get("2|CHE|false"), [1, "ARS"])
    assert.deepStrictEqual(found.byRow.get("2|MCI|false"), [2, "ARS"])
    assert.deepStrictEqual(found.byRow.get("1|ARS|false"), [0, "LIV"])
    assert.strictEqual(found.played.get("ARS"), 4)
  })

  it("reads the matches he played, one on for under half an hour as a partial, and none not yet over", () => {
    const found = Teammates.matches(season)
    const played = Teammates.outings(
      [game_(3, "LIV", true, 90, 6), game_(1, "LIV", true, 20, 1), game_(2, "CHE", false, 0, 0), game_(4, "LIV", true, 90, 2)],
      found,
    )

    assert.deepStrictEqual(played, [
      { game: 0, team: "ARS", partial: true, points: 1 },
      { game: 3, team: "ARS", partial: false, points: 6 },
    ])
  })

  it("says a teammate's status in a letter or his chance", () => {
    assert.strictEqual(Teammates.shortStatus(player({ id: 1, status: "s" })), "S")
    assert.strictEqual(Teammates.shortStatus(player({ id: 1, status: "i" })), "O")
    assert.strictEqual(Teammates.shortStatus(player({ id: 1, chanceOfPlaying: 75 })), "75%")
    assert.strictEqual(Teammates.shortStatus(player({ id: 1 })), "")
  })

  it("splits a player's points by a regular teammate out now, then by one back, widest gap first", () => {
    const found = Teammates.matches(season)
    const me = player({ id: 1, team: "ARS", position: "MID", starts: 4 })
    const out = player({ id: 2, team: "ARS", position: "MID", starts: 3, status: "i", chanceOfPlaying: 0, fullName: "Out Man" })
    const back = player({ id: 3, team: "ARS", position: "MID", starts: 3, name: "Back" , fullName: "" })
    const bench = player({ id: 4, team: "ARS", position: "MID", starts: 1, status: "i" })
    const outing = (game: number, points: number, partial = false): Teammates.Outing => ({ game, team: "ARS", partial, points })
    const roles = Teammates.roles(
      catalog(me, out, back, bench),
      found,
      new Map([
        [1, [outing(0, 2), outing(1, 8), outing(2, 10), outing(3, 4)]],
        [2, [outing(0, 0), outing(1, 0, true), outing(3, 0)]],
        [3, [outing(0, 0), outing(1, 0)]],
      ]),
    )
    const splits = roles.splits(me)

    assert.deepStrictEqual(splits.map((s) => [s.teammate.id, s.without, s.games, s.alongside, s.alongsideGames]), [
      [2, 9, 2, 3, 2],
      [3, 7, 2, 5, 2],
    ])
    const [now, later] = roles.dependences(me)
    assert.deepStrictEqual([now?.back, now?.direction, now?.tone, now?.label], [false, "boosted", "good", "Without Out Man (MID, O)"])
    assert.strictEqual(now?.figures, "9.0/game in 2 games · 3.0 with")
    assert.deepStrictEqual([later?.back, later?.direction, later?.label], [true, "behind", "With Back (MID, back)"])
    assert.strictEqual(later?.teammates[0]?.name, "Back")
  })

  it("leaves a teammate he never played without out, and one never beside him with no figure there", () => {
    const found = Teammates.matches(season)
    const me = player({ id: 1, starts: 4 })
    const mate = player({ id: 2, starts: 4, status: "d", chanceOfPlaying: 50 })
    const outing = (game: number): Teammates.Outing => ({ game, team: "ARS", partial: false, points: 3 })
    const always = Teammates.roles(catalog(me, mate), found, new Map([[1, [outing(0)]], [2, [outing(0)]]]))
    const never = Teammates.roles(catalog(me, mate), found, new Map([[1, [outing(0)]]]))

    assert.deepStrictEqual(always.splits(me), [])
    const [only] = never.dependences(me)
    assert.deepStrictEqual([only?.alongside, only?.tone, only?.figures], [null, "neutral", "never with · 3.0 without in 1 game"])
  })

  it("reads every split from one batch of the players' and their regulars' logs, kept under the last gameweek over", () =>
    Effect.gen(function* () {
      const me = player({ id: 1, starts: 4 })
      const mate = player({ id: 2, starts: 4, chanceOfPlaying: 50 })
      const asked: Array<readonly [ReadonlyArray<number>, number | undefined]> = []
      const roles = yield* Teammates.read([me]).pipe(
        Effect.provide(
          game({
            players: Effect.succeed(catalog(me, mate)),
            seasonFixtures: Effect.succeed(season),
            gameweeks: Effect.succeed([gameweek(1, "2026-08-15T10:00:00Z", { finished: true }), gameweek(2, "2026-08-22T10:00:00Z", { finished: true })]),
            playerSummaries: (ids, through) =>
              Effect.sync(() => {
                asked.push([ids, through])
                return { values: new Map([[1, { games: [game_(1, "LIV", true, 90, 7)], past: [] }]]), failures: new Map() }
              }),
          }),
        ),
      )

      assert.deepStrictEqual(asked, [[[1, 2], 2]])
      assert.strictEqual(roles.splits(me)[0]?.without, 7)
    }))

  it("reads no splits where the season will not load, nothing is over, or no player is asked about", () =>
    Effect.gen(function* () {
      const me = player({ id: 1 })
      const down = game({ players: Effect.succeed(catalog(me)), seasonFixtures: Effect.fail(new FplError({ detail: "down" })) })
      const early = game({ players: Effect.succeed(catalog(me)), gameweeks: Effect.succeed([gameweek(1, "2026-08-15T10:00:00Z")]) })

      for (const layer of [down, early]) {
        const roles = yield* Teammates.read([me]).pipe(Effect.provide(layer))
        assert.deepStrictEqual(roles.splits(me), [])
      }
      const none = yield* Teammates.read([]).pipe(
        Effect.provide(game({ gameweeks: Effect.succeed([gameweek(1, "2026-08-15T10:00:00Z", { finished: true })]) })),
      )
      assert.deepStrictEqual(none.dependences(me), [])
    }))
})
