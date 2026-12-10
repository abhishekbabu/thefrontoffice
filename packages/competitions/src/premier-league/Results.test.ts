import { assert, describe, it } from "@effect/vitest"
import { Fpl, FplError } from "@fo/platforms"
import { Effect, Option } from "effect"
import { armband, period } from "../shared/Bench"
import { catalog, fixture, game, gameweek, pick, player, squad, stat } from "../support/Fpl"
import * as PremierLeague from "./Provider"
import { eleven, worn } from "./Results"

const POSITIONS = ["GKP", "DEF", "DEF", "DEF", "DEF", "MID", "MID", "MID", "MID", "FWD", "FWD", "GKP", "DEF", "MID", "FWD"]
const PLAYERS = POSITIONS.map((position, i) => player({ id: i + 1, name: `P${i + 1}`, position, team: "ARS" }))
const PICKS = POSITIONS.map((_, i) => pick(i + 1, i + 1, { isCaptain: i === 5, isViceCaptain: i === 6, multiplier: i === 5 ? 2 : i < 11 ? 1 : 0 }))
const MATCH: Fpl.PlayerGame = { event: 1, opponent: "LIV", home: true, points: 5, minutes: 90, goals: 0, assists: 0, cleanSheets: 0, goalsConceded: 0, saves: 0, bonus: 0, defensiveContribution: 0, expectedGoals: 0, expectedAssists: 0 }
const live = (points: Readonly<Record<number, number>>) =>
  new Map(PLAYERS.map((p) => [p.id, stat({ points: points[p.id] ?? 1, minutes: points[p.id] === 0 ? 0 : 90 })] as const))

describe("a lineup against the best of the same players", () => {
  it("lists each player the best starts and yours sat, over the starter it leaves out", () => {
    const placed = (id: string, value: number, started: boolean) => ({ player_id: id, name: id, value, started })
    const found = period(1, [placed("a", 5, true), placed("b", 1, true), placed("c", 4, false), placed("d", 0.5, false)], new Set(["a", "c", "d"]))
    assert.deepStrictEqual([found.scored, found.best, found.benched.map((b) => [b.player, b.lost])], [6, 9.5, [["c", 3], ["d", 0.5]]])
    const level = period(1, [placed("a", 5, true)], new Set(["a"]), "2026-12-01", true)
    assert.deepStrictEqual([level.benched, level.inferred], [[], true])
    const captained = armband(found, placed("b", 1, true), placed("c", 4, false), 1)
    assert.deepStrictEqual([captained.scored, captained.best, captained.benched.at(-1)?.armband], [7, 13.5, true])
    assert.strictEqual(armband(found, undefined, undefined, 1).benched.length, 2)
  })

  it("reads your eleven after the auto-subs, the armband as the game scored it", () => {
    const subbed = squad(PICKS, { automaticSubs: [[13, 2]] })
    const found = eleven(1, subbed, catalog(...PLAYERS), live({ 13: 9, 6: 0, 7: 5 }))
    assert.isAbove(found.best, found.scored - 1)
    assert.deepStrictEqual(worn(subbed, live({ 6: 0 })), [7, 1])
    assert.deepStrictEqual(worn(squad(PICKS.map((p) => ({ ...p, isViceCaptain: false }))), live({ 6: 0 })), [6, 1])
    assert.deepStrictEqual(worn(squad([]), new Map()), [null, 1])
    const boosted = eleven(1, squad(PICKS, { activeChip: "bboost" }), catalog(...PLAYERS), live({}))
    assert.strictEqual(boosted.benched.filter((b) => !b.armband).length, 0)
  })
})

describe("the Premier League's season played", () => {
  const SEASON = [gameweek(1, "2026-08-15T17:30:00Z", { finished: true }), gameweek(2, "2026-08-22T10:00:00Z", { finished: true }), gameweek(3, "2026-08-29T10:00:00Z", { isCurrent: true })]
  const row = (entry: number): Fpl.TableRow => ({ rank: 1, entry, entryName: `T${entry}`, manager: "", total: 0, played: 0, won: 0, drawn: 0, lost: 0, pointsFor: 0 })
  const league = (isH2h: boolean): Fpl.MiniLeague => ({ id: 5, name: "L", rank: 1, isPrivate: true, rankCount: null, isH2h })
  const entry = (leagues: ReadonlyArray<Fpl.MiniLeague>): Fpl.Entry => ({ entryId: 7, name: "Seven", manager: "", overallPoints: 0, overallRank: 1, currentEvent: 3, leagues })
  const tie = (opponentEntry: number, myPoints: number, opponentPoints: number): Fpl.H2HMatch => ({ opponentEntry, opponentName: "", myPoints, opponentPoints })
  const provider = (leagues: ReadonlyArray<Fpl.MiniLeague>, fields: Parameters<typeof game>[0] = {}) =>
    PremierLeague.make(7, { week: () => Effect.succeed(Option.some({ "1": 4 })), keep: () => Effect.void }).pipe(
      Effect.provide(
        game({
          entry: () => Effect.succeed(entry(leagues)),
          gameweeks: Effect.succeed(SEASON),
          currentGameweek: Effect.succeed(Option.some(SEASON[2]!)),
          players: Effect.succeed(catalog(...PLAYERS)),
          squad: () => Effect.succeed(squad(PICKS)),
          standings: () => Effect.succeed([row(7), row(8)]),
          h2hSeason: (_league, e) => Effect.succeed(new Map([[1, e === 7 ? tie(8, 50, 40) : tie(7, 40, 50)]])),
          h2hMatch: () => Effect.succeed(Option.some(tie(8, 50, 40))),
          history: (e) => Effect.succeed([{ event: 1, points: e === 7 ? 60 : 55, transfersMade: 0, transfersCost: 4 }]),
          results: (weeks) => Effect.succeed(new Map(weeks.map((w) => [w, live({})] as const))),
          fixtures: () => Effect.succeed([fixture(3, "ARS", "LIV")]),
          playerSummaries: (ids) => Effect.succeed({ values: new Map(ids.map((id) => [id, { games: [MATCH], past: [] }] as const)), failures: new Map() }),
          ...fields,
        }),
      ),
    )

  it.effect("reads every manager's gameweeks, your elevens beside them, and nothing outside a league", () =>
    Effect.gen(function* () {
      const read = (leagues: ReadonlyArray<Fpl.MiniLeague>, fields: Parameters<typeof game>[0] = {}) =>
        Effect.flatMap(provider(leagues, fields), (p) => Option.getOrThrow(p.ports.SeasonResultsProvider).seasonResults("5"))
      const h2h = yield* read([league(true)])
      assert.deepStrictEqual(h2h.weeks.map((w) => w.scores.map((s) => [s.team_id, s.opponent, s.points])), [[["7", "8", 50], ["8", "7", 40]]])
      assert.strictEqual(h2h.lineups?.length, 2)
      const classic = yield* read([league(false)])
      assert.deepStrictEqual(classic.weeks.map((w) => w.scores.map((s) => s.points)), [[56, 51]])
      const unread = yield* read([league(true)], { results: () => Effect.fail(new FplError({ detail: "down" })) })
      assert.isNull(unread.lineups)
      const none = yield* read([])
      assert.deepStrictEqual([none.weeks, none.lineups], [[], null])
    }))

  it.effect("replays your ties from the second gameweek, and reads your squad's xP against what it scored", () =>
    Effect.gen(function* () {
      const p = yield* provider([league(true)])
      const forecast = Option.getOrThrow(p.ports.ForecastProvider)
      assert.deepStrictEqual(yield* forecast.playedWeeks("5"), [2])
      const [replayed] = yield* forecast.playedMatchups("5", 2)
      assert.deepStrictEqual([replayed?.mine, replayed?.theirs, replayed?.yours], [50, 40, true])
      assert.deepStrictEqual(yield* (yield* provider([league(false)])).ports.ForecastProvider.pipe(Option.getOrThrow).playedWeeks("5"), [])
      const none = yield* (yield* provider([league(true)], { h2hMatch: () => Effect.succeed(Option.none()) })).ports.ForecastProvider.pipe(Option.getOrThrow).playedMatchups("5", 2)
      assert.deepStrictEqual(none, [])
      const [source, games] = yield* Option.getOrThrow(p.ports.ProjectionHistoryProvider).projectedGames("5")
      assert.deepStrictEqual([source, games.length, games[0]?.projected, games[0]?.scored], ["FPL xP", 1, 4, 5])
      const early = yield* (yield* provider([league(true)], { gameweeks: Effect.succeed([SEASON[2]!]) })).ports.ProjectionHistoryProvider.pipe(Option.getOrThrow).projectedGames("5")
      assert.deepStrictEqual(early[1], [])
    }))
})
