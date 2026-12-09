import { SqliteClient } from "@effect/sql-sqlite-node"
import { assert, describe, it } from "@effect/vitest"
import { NodeFileSystem, NodePath } from "@effect/platform-node-shared"
import { CacheWrites, DiskCache, PyJson } from "@fo/platforms"
import { ConfigProvider, Duration, Effect, Layer, Option, Schema } from "effect"
import { SqlClient } from "effect/sql"
import { join } from "node:path"
import { inflateSync } from "node:zlib"
import * as Accuracy from "./Accuracy"
import * as Answers from "./Answers"
import * as Decisions from "./Decisions"
import * as Logs from "./Logs"
import { AnswerCache, ItemStateCache } from "./Caches"
import { cacheIn, FIXTURE, open, scratch } from "./support/Caches"

/**
 * Each store over a row of every kind the Python app keeps, copied from real
 * stores with every id and name a stand-in (`scripts/record_store_rows.py`).
 * The stores whose model the API owns (moves, verdicts, forecasts, replayed
 * weeks) are read here as lists of records until `@fo/domain` has their schemas.
 */

const ITEMS = join(FIXTURE, "items")
const ANSWERS = join(FIXTURE, "answers")

/** The raw JSON text of every row a fixture holds, by key, as Python wrote it. */
const rowsOf = (directory: string) =>
  Effect.gen(function* () {
    const sql = yield* SqlClient.SqlClient
    const rows = yield* sql<{ key: string; value: Uint8Array }>`SELECT key, value FROM entries`
    return new Map(rows.map((row) => [row.key, inflateSync(row.value).toString("utf8")]))
  }).pipe(Effect.provide(SqliteClient.layer({ filename: join(directory, DiskCache.DATABASE), readonly: true, disableWAL: true })))

const keyOf = (rows: ReadonlyMap<string, string>, prefix: string) => {
  const key = [...rows.keys()].find((found) => found.startsWith(prefix))
  assert.isDefined(key, `the fixture holds a ${prefix} row`)
  return key ?? ""
}

/** A row's last `:` part, and what precedes it. */
const split = (key: string, prefix: string) => key.slice(prefix.length)

const Records = Schema.Record(Schema.String, Schema.Unknown)

describe("each store reads the rows the Python app keeps", () => {
  it.effect("the day log: statuses, pre-game statuses, minutes and injuries", () =>
    Effect.gen(function* () {
      const rows = yield* rowsOf(ITEMS)
      const days = Logs.days(yield* cacheIn(ITEMS))
      const statuses = yield* days.statuses(split(keyOf(rows, Logs.STATUS), Logs.STATUS))
      const pregame = yield* days.pregame(split(keyOf(rows, Logs.PREGAME), Logs.PREGAME))
      const minutes = yield* days.minutes(split(keyOf(rows, Logs.MINUTES), Logs.MINUTES))
      const injuries = yield* days.injuries

      assert.isAbove(Object.keys(statuses).length, 0)
      assert.isAbove(Object.keys(pregame).length, 0)
      assert.isTrue(Object.values(minutes).every((played) => typeof played === "number"))
      const hurt = Object.values(injuries).flat()
      assert.isAbove(hurt.length, 0)
      assert.isTrue(hurt.every((row) => row.first <= row.last))
      assert.deepStrictEqual(yield* days.statuses("1999-01-01"), {})
    }))

  it.effect("the projection logs: NFL weeks, FPL gameweeks and NBA days' lines", () =>
    Effect.gen(function* () {
      const rows = yield* rowsOf(ITEMS)
      const cache = yield* cacheIn(ITEMS)
      const [nflSeason = "", nflWeek = ""] = split(keyOf(rows, Logs.NFL_PREGAME), Logs.NFL_PREGAME).split(":")
      const [fplSeason = "", gameweek = ""] = split(keyOf(rows, Logs.FPL_XP), Logs.FPL_XP).split(":")
      const nfl = yield* Logs.projections(cache).week(nflSeason, Number(nflWeek))
      const fpl = yield* Logs.projections(cache, Logs.FPL_XP).week(fplSeason, Number(gameweek))
      const lines = yield* Logs.gameProjections(cache).day(split(keyOf(rows, Logs.NBA_PROJECTED), Logs.NBA_PROJECTED))

      assert.isTrue(Option.isSome(nfl) && Object.keys(nfl.value).length > 0)
      assert.isTrue(Option.isSome(fpl) && Object.keys(fpl.value).length > 0)
      assert.isTrue(Option.isNone(yield* Logs.projections(cache).week(nflSeason, 99)))
      const line = Object.values(lines)[0]
      assert.isDefined(line)
      assert.isAbove(Object.keys(line?.stats ?? {}).length, 0)
    }))

  it.effect("ranks and ESPN's reports, reserve slots and depth-chart starters", () =>
    Effect.gen(function* () {
      const rows = yield* rowsOf(ITEMS)
      const cache = yield* cacheIn(ITEMS)
      const [rankLeague = "", rankDay = ""] = split(keyOf(rows, Logs.RANKS), Logs.RANKS).split(":")
      const report = split(keyOf(rows, Logs.REPORTS), Logs.REPORTS)
      const reportDay = report.slice(-10)
      const reportLeague = report.slice(0, -11)
      const [reserveLeague = "", reserveWeek = ""] = split(keyOf(rows, Logs.RESERVES), Logs.RESERVES).split(":")

      const signals = yield* Logs.ranks(cache).signals(rankLeague, rankDay)
      const reports = yield* Logs.ranks(cache).reports(reportLeague, reportDay)
      const reserved = yield* Logs.reserves(cache).week(reserveLeague, Number(reserveWeek))
      const starters = yield* Logs.starters(cache).day(split(keyOf(rows, Logs.STARTERS), Logs.STARTERS))

      assert.isTrue(Object.values(signals).every((found) => found.every((signal) => typeof signal === "number")))
      assert.isAbove(Object.keys(reports).length, 0)
      assert.isTrue(Option.isSome(reserved) && Object.values(reserved.value).every((held) => typeof held === "boolean"))
      assert.isTrue(Option.isSome(starters) && Object.keys(starters.value).length > 0)
    }))

  it.effect("the manager's decisions: to-do items and the untouchables", () =>
    Effect.gen(function* () {
      const rows = yield* rowsOf(ITEMS)
      const cache = yield* cacheIn(ITEMS)
      const states = yield* Decisions.items(cache).states(keyOf(rows, "items:"))
      const untouchable = yield* Decisions.playerLists(cache).playerIds(keyOf(rows, "untouchables:"))

      assert.isTrue(Object.entries(states).every(([key, state]) => state.key === key))
      assert.isAbove(untouchable.length, 0)
      assert.deepStrictEqual(yield* Decisions.playerLists(cache).playerIds("untouchables:nowhere:1"), [])
    }))

  it.effect("the accuracy page's lists: market calls, and the scopes forecasts are kept under", () =>
    Effect.gen(function* () {
      const rows = yield* rowsOf(ITEMS)
      const cache = yield* cacheIn(ITEMS)
      const calls = yield* Accuracy.marketCalls(cache).calls(keyOf(rows, "market:"))
      const forecasts = Accuracy.forecasts(cache, Records)
      const scopes = yield* forecasts.scopes

      assert.isAbove(calls.length, 0)
      assert.isTrue(calls.every((call) => ["sell_high", "hold", "buy_low"].includes(call.call)))
      assert.isAbove(scopes.length, 0)
      assert.isAbove((yield* forecasts.forecasts(keyOf(rows, "forecasts:nfl-sleeper"))).length, 0)
      assert.isAbove((yield* Accuracy.keptList(cache, Records).read(keyOf(rows, "hindcasts:"))).length, 0)
    }))

  it.effect("the lists of the API's own models: moves and verdicts", () =>
    Effect.gen(function* () {
      const rows = yield* rowsOf(ITEMS)
      const cache = yield* cacheIn(ITEMS)
      const moves = Decisions.listOf(cache, Records, Decisions.MOVES_KEEP_FOR)
      const verdicts = Decisions.listOf(cache, Records, Decisions.VERDICTS_KEEP_FOR, { lenient: true })

      for (const competition of ["nba-yahoo", "nfl-sleeper", "premier-league-fpl"]) {
        assert.isAbove((yield* moves.read(keyOf(rows, `moves:${competition}`))).length, 0, competition)
      }
      assert.isAbove((yield* verdicts.read(keyOf(rows, "verdicts:"))).length, 0)
      assert.deepStrictEqual(yield* moves.read("moves:nowhere:1"), [])
    }))

  it.effect("the kept answers, including one still filed under its competition's former name", () =>
    Effect.gen(function* () {
      const rows = yield* rowsOf(ANSWERS)
      const answers = Answers.make(yield* cacheIn(ANSWERS, "", "answers"))
      const scout = yield* answers.latest(keyOf(rows, "scout:nfl-sleeper"), Records)
      const former = keyOf(rows, "wire:NFL (Sleeper)")
      const current = former.replace("NFL (Sleeper)", "nfl-sleeper")
      const wire = yield* answers.latest(current, Records)

      assert.isTrue(Option.isSome(scout) && scout.value.inputs.length === 64)
      assert.isTrue(Option.isSome(wire))
    }))
})

describe("a store with nothing kept", () => {
  it.effect("reads as empty, never as a failure", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch())
      assert.deepStrictEqual(yield* Decisions.items(cache).states("items:nfl-sleeper:1"), {})
      assert.deepStrictEqual(yield* Logs.gameProjections(cache).day("2026-12-08"), {})
      assert.deepStrictEqual(yield* Logs.ranks(cache).signals("L", "2026-12-08"), {})
      assert.deepStrictEqual(yield* Logs.ranks(cache).reports("L", "2026-12-08"), {})
      assert.deepStrictEqual(yield* Logs.offers(cache).offers("L"), [])
      assert.isTrue(Option.isNone(yield* Answers.make(cache).latest("scout:nfl-sleeper:1", Records)))
    }).pipe(Effect.scoped))
})

describe("the caches the stores keep in", () => {
  it.effect("open the directories their settings name, under the names FO_TS_WRITES uses", () =>
    Effect.gen(function* () {
      const answers = yield* scratch()
      const items = yield* scratch()
      const env = ConfigProvider.fromUnknown({ ANSWER_CACHE_DIR: answers, ITEM_STATE_DIR: items, FO_TS_WRITES: "answers/*,items/*" })
      const layer = Layer.mergeAll(AnswerCache.layer(open), ItemStateCache.layer(open)).pipe(
        Layer.provide([NodeFileSystem.layer, NodePath.layer, CacheWrites.layerConfig]),
        Layer.provide(ConfigProvider.layer(env)),
      )
      const remembered = { answer: { call: "add" }, inputs: "d".repeat(64), answered_at: "2026-12-08T07:50:44.175292+00:00" }
      yield* Effect.gen(function* () {
        yield* Answers.make(yield* AnswerCache).save("scout:nfl-sleeper:1", Records, remembered)
        yield* Logs.projections(yield* ItemStateCache).keep("2026", 14, { p: 12.5 })
        yield* Logs.days(yield* ItemStateCache).keepInjuries({ p: [{ injury: "Ankle", first: "2026-12-01", last: "2026-12-08" }] })
      }).pipe(Effect.provide(layer))

      assert.deepStrictEqual([...(yield* rowsOf(answers)).values()], [PyJson.dumps(remembered)])
      const kept = yield* rowsOf(items)
      assert.strictEqual(kept.get("nfl-pregame:2026:14"), '{"p": 12.5}')
      assert.strictEqual(kept.get(Logs.INJURIES), '{"p": [{"injury": "Ankle", "first": "2026-12-01", "last": "2026-12-08", "rest": false}]}')
    }).pipe(Effect.scoped))
})

describe("each store writes back what Python wrote", () => {
  /** Keys whose JSON a JavaScript object reorders: an integer-like key comes first. */
  const reordered = (json: string) => /"\d+":/.test(json)

  it.effect("decodes and re-encodes every row it keeps to the same JSON", () =>
    Effect.gen(function* () {
      const directory = yield* scratch(ITEMS)
      const rows = yield* rowsOf(ITEMS)
      const cache = yield* cacheIn(directory, "items/*")
      const days = Logs.days(cache)
      const writes: Record<string, (key: string) => Effect.Effect<unknown, unknown>> = {
        [Logs.STATUS]: (key) => Effect.flatMap(days.statuses(split(key, Logs.STATUS)), (found) => days.keepStatuses(split(key, Logs.STATUS), found)),
        [Logs.MINUTES]: (key) => Effect.flatMap(days.minutes(split(key, Logs.MINUTES)), (found) => days.keepMinutes(split(key, Logs.MINUTES), found)),
        [Logs.INJURIES]: () => Effect.flatMap(days.injuries, days.keepInjuries),
        [Logs.STARTERS]: (key) =>
          Effect.flatMap(Logs.starters(cache).day(split(key, Logs.STARTERS)), (found) =>
            Logs.starters(cache).keep(split(key, Logs.STARTERS), Option.getOrElse(found, () => ({}))),
          ),
        "market:": (key) => Effect.flatMap(Accuracy.marketCalls(cache).calls(key), (calls) => Accuracy.marketCalls(cache).save(key, calls)),
        "items:": (key) => Effect.flatMap(Decisions.items(cache).states(key), (states) => Decisions.items(cache).save(key, states)),
        "untouchables:": (key) =>
          Effect.flatMap(Decisions.playerLists(cache).playerIds(key), (ids) => Decisions.playerLists(cache).save(key, ids)),
        [Logs.NBA_PROJECTED]: (key) => {
          const log = Logs.gameProjections(cache)
          return Effect.flatMap(log.day(split(key, Logs.NBA_PROJECTED)), (lines) => log.keep(split(key, Logs.NBA_PROJECTED), lines))
        },
      }
      const checked: Array<string> = []
      for (const [prefix, write] of Object.entries(writes)) {
        const key = keyOf(rows, prefix)
        yield* write(key)
        checked.push(key)
      }
      const written = yield* rowsOf(directory)
      for (const key of checked) {
        const python = rows.get(key) ?? ""
        const mine = written.get(key) ?? ""
        if (reordered(python)) assert.deepStrictEqual(PyJson.loads(mine), PyJson.loads(python), key)
        // Byte for byte, but for a whole float, which JavaScript cannot tell from an int: Python's `0.0` comes back `0`.
        else assert.strictEqual(mine, python.replace(/(?<=[\s:[,]-?\d+)\.0(?=[,}\]])/g, ""), key)
      }
    }).pipe(Effect.scoped))

  it.effect("keeps a forecast's scope listed once", () =>
    Effect.gen(function* () {
      const cache = yield* cacheIn(yield* scratch(), "items/*")
      const forecasts = Accuracy.forecasts(cache, Records)
      yield* forecasts.save("forecasts:nfl-sleeper:1", [{ week: 1 }])
      yield* forecasts.save("forecasts:nfl-sleeper:1", [{ week: 2 }])

      assert.deepStrictEqual(yield* forecasts.scopes, ["forecasts:nfl-sleeper:1"])
      assert.deepStrictEqual(yield* forecasts.forecasts("forecasts:nfl-sleeper:1"), [{ week: 2 }])
    }).pipe(Effect.scoped))

  it.effect("keeps every log's entry under the key Python reads it from", () =>
    Effect.gen(function* () {
      const directory = yield* scratch()
      const cache = yield* cacheIn(directory, "items/*")
      yield* Logs.days(cache).keepPregame("2026-12-08", { p: "GTD" })
      yield* Logs.projections(cache, Logs.FPL_XP).keep("2026", 15, { p: 4.5 })
      yield* Logs.ranks(cache).keep("L", "2026-12-08", { p: [1, 2.5] })
      yield* Logs.ranks(cache).keepReports("L", "2026-12-08", { p: { status: "Out", returns: null, note: "" } })
      yield* Logs.reserves(cache).keep("L", 14, { p: true })
      yield* Logs.offers(cache).keep("L", [
        { key: "o", gives: ["1"], asks: ["2"], teams: ["a", "b"], day: "2026-12-08", status: "refused", last_seen: null, stage: "" },
      ])
      yield* Decisions.one(cache, Records, Decisions.BUILDS_KEEP_FOR).save("builds:x:1", { punt: "FG%" })

      assert.deepStrictEqual([...(yield* rowsOf(directory)).keys()].sort(), [
        "builds:x:1",
        "fpl-xp:2026:15",
        "nba-pregame:2026-12-08",
        "nfl-reserve:L:14",
        "offers:L",
        "ranks:L:2026-12-08",
        "reports:L:2026-12-08",
      ])
      assert.strictEqual((yield* Logs.offers(cache).offers("L"))[0]?.status, "unknown")
      assert.deepStrictEqual(yield* Decisions.one(cache, Records, Decisions.BUILDS_KEEP_FOR).read("builds:x:1"), Option.some({ punt: "FG%" }))
      assert.strictEqual(Duration.toDays(Logs.STARTERS_KEEP_FOR), 30)
    }).pipe(Effect.scoped))
})
