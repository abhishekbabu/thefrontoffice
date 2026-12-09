import { assert, describe, it } from "@effect/vitest"
import { Fpl, FplError } from "@fo/platforms"
import { DateTime, Effect, Option } from "effect"
import { TestClock } from "effect/testing"
import { catalog, fixture, game, gameweek, instant, pick, player, squad, stat } from "../support/Fpl"
import { roster } from "./Rules"
import * as Week from "./Week"

const down = Effect.fail(new FplError({ detail: "down" }))
const opponent = (fields: Partial<Fpl.Opponent> = {}): Fpl.Opponent => ({
  club: "LIV",
  difficulty: 3,
  home: true,
  started: false,
  finished: false,
  kickoff: null,
  ...fields,
})

const SEASON = [
  gameweek(1, "2026-08-15T10:00:00Z", { finished: true, averageScore: 55 }),
  gameweek(2, "2026-08-22T10:00:00Z", { isCurrent: true }),
  gameweek(3, "2026-08-29T10:00:00Z"),
  gameweek(4, "2026-09-05T10:00:00Z"),
]

const saka = player({ id: 1, team: "ARS", expectedThis: 4, status: "d", chanceOfPlaying: 75 })
const rice = player({ id: 2, team: "ARS", position: "MID", expectedThis: 3 })
const salah = player({ id: 3, team: "LIV", expectedThis: 6 })
const mine = squad([pick(1, 1, { isCaptain: true, multiplier: 2 }), pick(2, 12)])
const theirs = squad([pick(3, 1, { isViceCaptain: true })])
const entry = (leagues: ReadonlyArray<Fpl.MiniLeague>): Fpl.Entry => ({
  entryId: 7,
  name: "Seven",
  manager: "",
  overallPoints: 0,
  overallRank: 0,
  currentEvent: 2,
  leagues,
})
const h2h: Fpl.MiniLeague = { id: 5, name: "H", rank: 1, isPrivate: true, rankCount: null, isH2h: true }
const tie: Fpl.H2HMatch = { opponentEntry: 8, opponentName: "Eight", myPoints: 60, opponentPoints: 50 }

/** The game in gameweek 2, current, with `fixtures` and `live` in it. */
const playing = (fields: Parameters<typeof game>[0] = {}) =>
  game({
    currentGameweek: Effect.succeed(Option.some(SEASON[1]!)),
    upcomingGameweek: Effect.succeed(SEASON[2]!),
    gameweeks: Effect.succeed(SEASON),
    players: Effect.succeed(catalog(saka, rice, salah)),
    entry: () => Effect.succeed(entry([h2h])),
    squad: (id) => Effect.succeed(id === 7 ? mine : theirs),
    h2hMatch: () => Effect.succeed(Option.some(tie)),
    standings: () => Effect.succeed([{ rank: 1, entry: 7, entryName: "", manager: "", total: 3, played: 1, won: 1, drawn: 0, lost: 0, pointsFor: 0 }]),
    ...fields,
  })

describe("which gameweek", () => {
  it.effect("reads a gameweek over once every match is, and focuses on the next once it is", () =>
    Effect.gen(function* () {
      const done = playing({ fixtures: () => Effect.succeed([fixture(2, "ARS", "LIV", { finished: true })]) })
      const going = playing({ fixtures: () => Effect.succeed([fixture(2, "ARS", "LIV", { started: true })]) })
      const empty = playing()

      assert.strictEqual((yield* Week.focus.pipe(Effect.provide(done))).id, 3)
      assert.strictEqual((yield* Week.focus.pipe(Effect.provide(going))).id, 2)
      assert.isFalse(yield* Week.over(SEASON[1]!).pipe(Effect.provide(empty)))
      assert.isTrue(yield* Week.over(SEASON[0]!).pipe(Effect.provide(empty)))
      const before = game({ upcomingGameweek: Effect.succeed(SEASON[0]!) })
      assert.strictEqual((yield* Week.focus.pipe(Effect.provide(before))).id, 1)
      const last = playing({
        upcomingGameweek: Effect.succeed(SEASON[1]!),
        fixtures: () => Effect.succeed([fixture(2, "ARS", "LIV", { finished: true })]),
      })
      assert.strictEqual((yield* Week.focus.pipe(Effect.provide(last))).id, 2)
    }))

  it.effect("finds a gameweek by its number, and none for one the season does not have", () =>
    Effect.gen(function* () {
      assert.strictEqual((yield* Week.numbered(3).pipe(Effect.provide(playing()))).id, 3)
      const missing = yield* Effect.flip(Week.numbered(99).pipe(Effect.provide(playing())))
      assert.deepStrictEqual([missing.code, missing.detail], ["not_found", "Nothing answers to gameweek 99 of the season."])
      assert.deepStrictEqual(yield* Week.weekRange(3, 9).pipe(Effect.provide(playing())), { week: 3, current: 9, first: 1, last: 9 })
    }))
})

describe("the squads in a gameweek", () => {
  it.effect("finds no tie in a classic league, and carries on without one, its records or its squad where they will not load", () =>
    Effect.gen(function* () {
      const classic = playing({ entry: () => Effect.succeed(entry([{ ...h2h, isH2h: false }])) })
      assert.isNull(yield* Week.tie("5", 7, 2).pipe(Effect.provide(classic)))
      assert.isNull(yield* Week.tie("6", 7, 2).pipe(Effect.provide(playing())))
      assert.isNull(yield* Week.tie("5", 7, 2).pipe(Effect.provide(playing({ h2hMatch: () => down }))))
      assert.deepStrictEqual(yield* Week.tie("5", 7, 2).pipe(Effect.provide(playing())), tie)
      assert.strictEqual((yield* Week.records("5").pipe(Effect.provide(playing({ standings: () => down })))).size, 0)
      assert.isNull(yield* Week.tieRoster(tie, 2).pipe(Effect.provide(playing({ squad: () => down }))))
      assert.isNull(yield* Week.tieRoster(null, 2).pipe(Effect.provide(playing())))
      assert.isNull(yield* Week.pointsIn(7, 2).pipe(Effect.provide(playing({ history: () => down }))))
      assert.strictEqual(
        yield* Week.pointsIn(7, 1).pipe(Effect.provide(playing({ history: () => Effect.succeed([{ event: 1, points: 44, transfersMade: 0, transfersCost: 0 }]) }))),
        44,
      )
      assert.strictEqual((yield* Week.livePoints(2).pipe(Effect.provide(playing({ live: () => down })))).size, 0)
    }))
})

describe("a row of the week", () => {
  it("is final once every match of his is, live from the first kickoff or minute, projected before", () => {
    assert.strictEqual(Week.scoring([opponent({ finished: true, started: true })], undefined), "final")
    assert.strictEqual(Week.scoring([opponent({ started: true })], undefined), "live")
    assert.strictEqual(Week.scoring([opponent()], stat({ minutes: 10 })), "live")
    assert.strictEqual(Week.scoring([], undefined), "projected")
  })

  it("tones a haul and a blank, and before kickoff a flag or a missing match", () => {
    assert.strictEqual(Week.spotTone(null, "", false), "neutral")
    assert.strictEqual(Week.spotTone(null, "doubt", false), "warning")
    assert.strictEqual(Week.spotTone(null, "", true), "warning")
    assert.strictEqual(Week.spotTone(12, "", false), "good")
    assert.strictEqual(Week.spotTone(1, "", false), "warning")
    assert.strictEqual(Week.spotTone(6, "", false), "neutral")
  })

  it("starts at a double's earlier kickoff, and none where FPL set no time", () => {
    const early = instant("2026-08-22T11:30:00Z")
    const late = instant("2026-08-25T19:00:00Z")
    assert.isTrue(DateTime.Equivalence(Week.firstKickoff([opponent({ kickoff: late }), opponent({ kickoff: early }), opponent()])!, early))
    assert.isNull(Week.firstKickoff([opponent()]))
  })

  it("projects, scores and marks a row as FPL counts it", () => {
    const fixtures = new Map([["ARS", [opponent({ kickoff: instant("2026-08-22T11:30:00Z") })]]])
    const before = Week.spot(pick(1, 1, { isCaptain: true, multiplier: 2 }), saka, fixtures, new Map())
    const vice = Week.spot(pick(1, 1, { isViceCaptain: true }), saka, new Map([["ARS", [opponent({ started: true })]]]), new Map())
    const unknown = Week.spot(pick(1, 1), saka, new Map(), new Map(), () => null)

    assert.deepStrictEqual([before.mark, before.value, before.projection, before.kickoff, before.games_left], [
      "C",
      "8.0 xPts",
      "8.0",
      "2026-08-22T11:30:00Z",
      1,
    ])
    assert.include(before.detail, "· doubtful 75%")
    assert.deepStrictEqual([vice.mark, vice.value, vice.scored, vice.kickoff], ["VC", "0 pts", "0", null])
    assert.deepStrictEqual([unknown.value, unknown.projection, unknown.tone], ["—", "", "warning"])
  })

  it("sums a side's projection until a starter kicks off, then its points beside it", () => {
    const team = roster(mine, catalog(saka, rice))
    const quiet = new Map([["ARS", [opponent()]]])
    const kicked = new Map([["ARS", [opponent({ started: true })]]])

    assert.strictEqual(Week.sidePoints(null, team, quiet, (p, pl) => pl.expectedThis * Math.max(p.multiplier, 1)), "8.0 proj")
    assert.strictEqual(Week.sidePoints(null, team, kicked, () => 2), "0 pts · 2.0 proj")
    assert.strictEqual(Week.sidePoints(31, team, quiet, () => null), "31 pts")
    assert.strictEqual(Week.sidePoints(null, team, quiet, () => null), "")
  })

  it("projects only the gameweek after the one played, at each player's worth", () => {
    const value = Object.assign((p: Fpl.Player) => p.id * 2, {})
    assert.strictEqual(Week.projectedFor(3, 2, value)(pick(1, 1, { multiplier: 2 }), saka), 4)
    assert.isNull(Week.projectedFor(4, 2, value)(pick(1, 1), saka))
  })
})

describe("a gameweek browsed", () => {
  const value = () => 5
  const at = <A, E, R>(iso: string, effect: Effect.Effect<A, E, R>) =>
    Effect.gen(function* () {
      yield* TestClock.setTime(DateTime.toEpochMillis(instant(iso)))
      return yield* effect
    })

  it.effect("shows one under way by its live score, both sides' rows and records", () =>
    Effect.gen(function* () {
      const live = playing({
        fixtures: () => Effect.succeed([fixture(2, "ARS", "LIV", { started: true })]),
        live: () => Effect.succeed(new Map([[1, stat({ points: 9, minutes: 60 })]])),
      })
      const summary = yield* Week.browsed(7, "5", 2, value).pipe(Effect.provide(live))

      assert.strictEqual(summary.window, "Gameweek 2 · in progress")
      assert.deepStrictEqual(summary.headline.map((s) => [s.label, s.value]), [["Live", "60 – 50"]])
      assert.deepStrictEqual([summary.mine?.record, summary.mine?.points, summary.mine?.detail], ["1W 0D 0L", "18 pts · 8.0 proj", "GW2"])
      assert.deepStrictEqual([summary.opponent?.name, summary.opponent?.points, summary.opponent?.record], ["Eight", "50 pts · 6.0 proj", ""])
      assert.isNull(summary.result)
      assert.deepStrictEqual(summary.weeks, { week: 2, current: 2, first: 1, last: 4 })
    }))

  it.effect("shows one played as it finished, by FPL's own total where there was no tie", () =>
    Effect.gen(function* () {
      const classic = playing({
        entry: () => Effect.succeed(entry([])),
        history: () => Effect.succeed([{ event: 1, points: 72, transfersMade: 0, transfersCost: 0 }]),
      })
      const summary = yield* Week.browsed(7, "5", 1, value).pipe(Effect.provide(classic))

      assert.strictEqual(summary.window, "Gameweek 1 · final")
      assert.deepStrictEqual(summary.headline.map((s) => [s.label, s.value]), [["Points", "72"], ["Average", "55"]])
      assert.isNull(summary.opponent)
      assert.strictEqual(summary.mine?.detail, "GW1")
      const tied = yield* Week.browsed(7, "5", 1, value).pipe(Effect.provide(playing()))
      assert.deepStrictEqual([tied.result?.outcome, tied.headline[0]?.label], ["won", "Final"])
    }))

  it.effect("shows one to come by its deadline, the squad as last picked, projected only the gameweek next", () =>
    at(
      "2026-08-23T00:00:00Z",
      Effect.gen(function* () {
        const next = yield* Week.browsed(7, "5", 3, value).pipe(Effect.provide(playing()))
        const later = yield* Week.browsed(7, "5", 4, value).pipe(Effect.provide(playing()))

        assert.deepStrictEqual(next.headline.map((s) => [s.label, s.value]), [["Deadline", "Sat 29 Aug, 10:00"]])
        assert.strictEqual(next.window, "Gameweek 3 · deadline Sat 29 Aug, 10:00")
        assert.deepStrictEqual([next.mine?.detail, next.mine?.points], ["GW2 picks", "10.0 proj"])
        assert.strictEqual(later.mine?.points, "")
        assert.strictEqual(later.opponent?.name, "Eight")
      }),
    ))

  it.effect("leaves a gameweek not yet kicked off unscored", () =>
    Effect.gen(function* () {
      const quiet = playing({ fixtures: () => Effect.succeed([fixture(2, "ARS", "LIV")]) })
      const summary = yield* Week.browsed(7, "5", 2, value).pipe(Effect.provide(quiet))

      assert.strictEqual(summary.mine?.points, "8.0 proj")
      assert.deepStrictEqual(summary.headline, [])
    }))
})
