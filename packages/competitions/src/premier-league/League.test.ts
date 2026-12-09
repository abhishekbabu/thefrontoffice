import { assert, describe, it } from "@effect/vitest"
import { type Fpl, FplError } from "@fo/platforms"
import { DateTime, Effect } from "effect"
import { catalog, fixture, game, gameweek, instant, pick, player, squad } from "../support/Fpl"
import { activity, blanks, build, lineup, matches, seasonHeadline, seasonMoves, tieScore } from "./League"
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

const transfer = (elementIn: number, elementOut: number, event: number, time: string): Fpl.TransferMade => ({
  elementIn,
  elementInCost: 50,
  elementOut,
  event,
  time: instant(time),
  at: time,
})

const row = (entry: number, entryName: string, fields: Partial<Fpl.TableRow> = {}): Fpl.TableRow => ({
  rank: 1,
  entry,
  entryName,
  manager: `M${entry}`,
  total: 30,
  played: 0,
  won: 0,
  drawn: 0,
  lost: 0,
  pointsFor: 0,
  ...fields,
})

const league = (fields: Partial<Fpl.MiniLeague> = {}): Fpl.MiniLeague => ({
  id: 5,
  name: "L",
  rank: 2,
  isPrivate: true,
  rankCount: 12,
  isH2h: false,
  ...fields,
})

const members = [row(7, "Mine"), row(8, "Theirs"), row(9, "Broken")]
const transfers: Record<number, ReadonlyArray<Fpl.TransferMade>> = {
  7: [transfer(1, 2, 4, "2026-09-01T10:00:00.123456Z"), transfer(3, 4, 4, "2026-09-01T09:00:00Z"), transfer(1, 3, 1, "2026-08-10T10:00:00Z")],
  8: [transfer(2, 99, 3, "2026-08-25T10:00:00Z"), transfer(4, 1, 5, "2026-09-08T10:00:00Z")],
}
const moving = game({
  players: Effect.succeed(catalog(player({ id: 1, name: "Saka" }), player({ id: 2, name: "Rice" }), player({ id: 3 }), player({ id: 4 }))),
  standings: () => Effect.succeed(members),
  transfers: (entry) => (entry === 9 ? Effect.fail(new FplError({ detail: "down" })) : Effect.succeed(transfers[entry] ?? [])),
  chipsPlayed: (entry) => Effect.succeed(entry === 8 ? [{ name: "wildcard", event: 5 }] : []),
})

describe("the league's transfers", () => {
  it.effect("lists the last gameweeks' moves newest first, a row a manager a gameweek, a chip's rebuild named", () =>
    Effect.gen(function* () {
      const rows = yield* activity(members, 7, 5, 8).pipe(Effect.provide(moving))

      assert.deepStrictEqual(rows.map((r) => [r.who, r.what, r.is_mine, r.is_opponent]), [
        ["Theirs", "GW5 · Wildcard", false, true],
        ["Mine", "GW4 · 2 transfers", true, false],
        ["Theirs", "GW3 · 1 transfer", false, true],
      ])
      assert.strictEqual(rows[1]?.detail, "+Saka, +P3, -Rice, -P4")
      assert.strictEqual(rows[1]?.at, "2026-09-01T10:00:00.123456Z")
      assert.strictEqual(rows[2]?.moves[1]?.player, "99")
      assert.deepStrictEqual(yield* activity([row(7, "Mine")], 7, 9).pipe(Effect.provide(moving)), [])
    }))

  it.effect("logs the season's moves oldest first, a Wildcard's rebuild and a member that will not load left out", () =>
    Effect.gen(function* () {
      const log = yield* seasonMoves(league(), 7, 6).pipe(Effect.provide(moving))

      assert.deepStrictEqual(log.moves.map((r) => [r.who, r.what]), [
        ["Mine", "GW1 · 1 transfer"],
        ["Theirs", "GW3 · 1 transfer"],
        ["Mine", "GW4 · 2 transfers"],
      ])
      assert.deepStrictEqual([log.weeks, log.teams.map((t) => [t.name, t.is_mine])], [6, [["Mine", true], ["Theirs", false], ["Broken", false]]])
      assert.strictEqual((yield* seasonMoves(league(), 7, 0).pipe(Effect.provide(moving))).weeks, 1)
    }))
})

describe("the season page", () => {
  const SEASON = [gameweek(1, "2026-08-15T10:00:00Z", { finished: true }), gameweek(2, "2026-08-22T10:00:00Z")]
  const tie = { opponentEntry: 8, opponentName: "Theirs", myPoints: 50, opponentPoints: 60 }
  const pages = (h2h: Partial<Parameters<typeof game>[0]> = {}) =>
    game({
      gameweeks: Effect.succeed(SEASON),
      fixtures: () => Effect.succeed([fixture(2, "ARS", "LIV")]),
      players: Effect.succeed(catalog()),
      standings: () => Effect.succeed([row(7, "Mine", { total: 9, pointsFor: 1234, played: 1, won: 1 }), row(8, "Theirs")]),
      h2hSeason: () => Effect.succeed(new Map([[1, tie], [2, tie]])),
      ...h2h,
    })

  it.effect("lists a head-to-head season's ties, a result once FPL calls a gameweek finished, and its table on league points", () =>
    Effect.gen(function* () {
      const page = yield* build(league({ isH2h: true }), 7, 2).pipe(Effect.provide(pages()))

      assert.deepStrictEqual(page.season.map((r) => [r.opponent, r.result, r.outcome, r.is_current]), [
        ["Theirs", "50-60", "lost", false],
        ["Theirs", "", null, true],
      ])
      assert.deepStrictEqual(page.standings.map((r) => [r.points, r.record, r.is_mine]), [
        ["9 (1,234 pts)", "1W 0D 0L", true],
        ["30 (0 pts)", "", false],
      ])
      assert.strictEqual(page.matches.length, 1)
      const blank = yield* build(league({ isH2h: true }), 7, 2).pipe(
        Effect.provide(pages({ h2hSeason: () => Effect.fail(new FplError({ detail: "down" })) })),
      )
      assert.deepStrictEqual(blank.season.map((r) => r.detail), ["no tie", "no tie"])
    }))

  it.effect("gives a classic league its calendar without opponents, and an id with no table its matches alone", () =>
    Effect.gen(function* () {
      const classic = yield* build(league(), 7, 2).pipe(Effect.provide(pages()))
      const none = yield* build(null, 7, 2).pipe(Effect.provide(pages()))

      assert.deepStrictEqual(classic.season.map((r) => [r.opponent, r.detail, r.date]), [
        ["", "", "Sat 15 Aug, 10:00"],
        ["", "", "Sat 22 Aug, 10:00"],
      ])
      assert.deepStrictEqual(classic.standings.map((r) => r.points), ["9", "30"])
      assert.deepStrictEqual([none.season, none.standings, none.matches.length], [[], [], 1])
    }))

  it("heads the season with the overall figures, and the mini-league where the id names one", () => {
    const entry: Fpl.Entry = {
      entryId: 7,
      name: "Mine",
      manager: "",
      overallPoints: 1234,
      overallRank: 56789,
      currentEvent: 2,
      leagues: [league({ id: 5 })],
    }
    assert.deepStrictEqual(seasonHeadline(entry, "5").map((s) => [s.label, s.value]), [
      ["Points", "1,234"],
      ["Overall rank", "56,789"],
      ["Mini-league", "2 of 12"],
    ])
    assert.strictEqual(seasonHeadline(entry, "6").length, 2)
    assert.isTrue(DateTime.isDateTime(instant("2026-01-01T00:00:00Z")))
  })
})
