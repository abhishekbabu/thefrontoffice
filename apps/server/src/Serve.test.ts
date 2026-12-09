import { ErrorBody } from "@fo/api"
import { assert, describe, it } from "@effect/vitest"
import { Effect, Schema } from "effect"
import { fileURLToPath } from "node:url"
import { recorded } from "./FplGoldens.test"
import { network, refused, send, stoppedAt } from "./support/Gateway"

/** A league read for the Premier League on FPL, at its v2 path. */
const fpl = (rest: string) => new Request(`http://gateway.test/api/competitions/premier-league/platforms/fpl/leagues/1/${rest}`)

const json = (response: Response) => Effect.promise((): Promise<unknown> => response.json())

const failureOf = (response: Response) => Effect.flatMap(json(response), Schema.decodeUnknownEffect(ErrorBody))

describe("a ported read", () => {
  it.effect("names what to set when no FPL entry is configured, and reads one that is not a number as none", () =>
    Effect.gen(function* () {
      const unset = yield* send(refused, fpl("teams"), { ...recorded, env: { FPL_CACHE_DIR: recorded.env.FPL_CACHE_DIR } })
      const garbled = yield* send(refused, fpl("teams"), { ...recorded, env: { ...recorded.env, FPL_ENTRY_ID: "abc" } })
      const body = yield* failureOf(unset)

      assert.strictEqual(unset.status, 409)
      assert.strictEqual(body.code, "not_configured")
      assert.include(body.detail, "FPL_ENTRY_ID")
      assert.strictEqual(body.remedy?.action, "settings")
      assert.strictEqual(garbled.status, 409)
    }))

  it.effect("goes to FPL for what the cache holds no longer, and says the game is down where it cannot", () =>
    Effect.gen(function* () {
      const later = { ...recorded, clock: stoppedAt(recorded.clock.currentTimeMillisUnsafe() + 7 * 3_600_000) }
      const missing = { ...recorded, env: { ...recorded.env, FPL_CACHE_DIR: fileURLToPath(new URL("./fixtures/missing/", import.meta.url)) } }
      for (const setup of [later, missing]) {
        const response = yield* send(refused, fpl("teams"), setup)
        const body = yield* failureOf(response)

        assert.strictEqual(response.status, 503)
        assert.strictEqual(body.code, "platform_unavailable")
        assert.strictEqual(body.remedy?.action, "retry")
      }
    }))

  it.effect("leaves the read to the Python app where the port matrix does not list it, or another competition asks", () =>
    Effect.gen(function* () {
      const python = network(() => Response.json([]))
      yield* send(python.fetch, fpl("teams"), { ...recorded, env: { ...recorded.env, FO_PORTED: "none" } })
      yield* send(python.fetch, new Request("http://gateway.test/api/competitions/nfl/platforms/sleeper/leagues/7/teams"), recorded)

      assert.deepStrictEqual(
        python.received.map(({ url }) => url),
        [
          "http://127.0.0.1:8000/api/competitions/premier-league-fpl/leagues/1/teams",
          "http://127.0.0.1:8000/api/competitions/nfl-sleeper/leagues/7/teams",
        ],
      )
    }))

  it.effect("refuses a port the competition lacks as Python does, and leaves one it has elsewhere to Python", () =>
    Effect.gen(function* () {
      const python = network(() => Response.json({ players: [], total: 0, offset: 0, limit: 50, positions: [], views: [], hints: {}, budget: [], watchable: false, picks: [], punted: [] }))
      const env = { ...recorded.env, FO_PORTED: "league.needs@premier-league-fpl,freeAgents.page@premier-league-fpl" }
      const needs = yield* send(python.fetch, fpl("teams/needs"), { ...recorded, env })
      const byNeeds = yield* send(python.fetch, fpl("free-agents?sort=needs"), { ...recorded, env })
      const body = yield* failureOf(needs)

      assert.strictEqual(needs.status, 404)
      assert.strictEqual(body.code, "unsupported")
      assert.strictEqual(body.detail, "FPL (Fantasy Premier League) does not support reading each team's needs.")
      assert.strictEqual(byNeeds.status, 200)
      assert.deepStrictEqual(
        python.received.map(({ url }) => url),
        ["http://127.0.0.1:8000/api/competitions/premier-league-fpl/leagues/1/free-agents?sort=needs"],
      )
    }))

  it.effect("flags each competition answered here by what its provider offers, and the rest as Python says", () =>
    Effect.gen(function* () {
      const listed = (competition: string, platform: string) => ({
        key: `${competition}-${platform}`,
        sport: "s",
        competition,
        platform,
        label: "l",
        name: "n",
        week_word: "week",
        judges_wire: true,
        plans_weeks: false,
        plans_moves: false,
        browses_weeks: false,
        browses_days: true,
        draws_grid: false,
        finds_trades: true,
        evaluates_offers: false,
        counters_offers: false,
        shops_players: false,
        logs_trades: false,
        forecasts: false,
        grades_calls: false,
        reads_luck: false,
        reads_race: false,
        reads_needs: true,
        profiles_managers: false,
        searches_players: false,
        reads_trends: false,
        refreshes: false,
        dates_reads: false,
        syncs: false,
        one_squad: true,
        configured: true,
        requires: "",
        blocked: null,
      })
      const python = network(() => Response.json([listed("nfl", "sleeper"), listed("premier-league", "fpl")]))
      const response = yield* send(python.fetch, new Request("http://gateway.test/api/competitions"), recorded)
      const [nfl, premier] = (yield* json(response)) as Array<Record<string, unknown>>

      assert.deepStrictEqual(nfl, listed("nfl", "sleeper"))
      // As `FPLProvider` implements its ports: the Python app's own flags for it.
      assert.deepStrictEqual(
        Object.fromEntries(Object.entries(premier!).filter(([, value]) => typeof value === "boolean")),
        {
          judges_wire: false,
          plans_weeks: true,
          plans_moves: true,
          browses_weeks: true,
          browses_days: false,
          draws_grid: true,
          finds_trades: false,
          evaluates_offers: false,
          counters_offers: false,
          shops_players: false,
          logs_trades: false,
          forecasts: true,
          grades_calls: true,
          reads_luck: true,
          reads_race: false,
          reads_needs: false,
          profiles_managers: true,
          searches_players: true,
          reads_trends: true,
          refreshes: true,
          dates_reads: true,
          syncs: false,
          one_squad: true,
          configured: true,
        },
      )
    }))

  it.effect("passes Python's own failure to list the competitions on", () =>
    Effect.gen(function* () {
      const response = yield* send(refused, new Request("http://gateway.test/api/competitions"), recorded)

      assert.strictEqual(response.status, 503)
    }))
})

describe("shadow mode", () => {
  const shadowing = (logged: Array<string>, env: Record<string, string> = {}) => ({
    ...recorded,
    env: { ...recorded.env, FO_SHADOW: "true", ...env },
    logged,
  })

  it.effect("asks the Python app too and says the answers agree, answering with its own", () =>
    Effect.gen(function* () {
      const logged: Array<string> = []
      const mine = yield* json(yield* send(refused, fpl("players?search=son"), recorded))
      const python = network(() => Response.json(mine))
      const response = yield* send(python.fetch, fpl("players?search=son"), shadowing(logged))

      assert.deepStrictEqual(yield* json(response), mine)
      assert.deepStrictEqual(python.received.map(({ url }) => url), ["http://127.0.0.1:8000/api/competitions/premier-league-fpl/leagues/1/players?search=son"])
      assert.isTrue(logged.some((line) => line.includes("shadow players.search@premier-league-fpl: same as Python")))
    }))

  it.effect("says where the two answers part, by JSON path", () =>
    Effect.gen(function* () {
      const logged: Array<string> = []
      const python = network(() => Response.json([{ player_id: "1", name: "Somebody else", detail: "" }]))
      yield* send(python.fetch, fpl("players?search=son"), shadowing(logged))

      assert.isTrue(logged.some((line) => line.includes("differs from Python at $[0].")))
    }))

  it.effect("says a field one side lacks, the other side's value cut short where it is long", () =>
    Effect.gen(function* () {
      const logged: Array<string> = []
      const mine = (yield* json(yield* send(refused, fpl("freshness"), recorded))) as Record<string, unknown>
      const python = network(() => Response.json({ ...mine, extra: "x".repeat(400) }))
      yield* send(python.fetch, fpl("freshness"), shadowing(logged))

      const line = logged.find((found) => found.includes("differs from Python at $.extra"))
      assert.include(line, "here undefined")
      assert.include(line, "...")
    }))

  it.effect("compares a refusal by its status and condition", () =>
    Effect.gen(function* () {
      const logged: Array<string> = []
      const python = network(() => Response.json({ detail: "No team abc in this league.", code: "not_found", remedy: null }, { status: 404 }))
      const response = yield* send(python.fetch, fpl("teams/abc/roster"), shadowing(logged))
      const elsewhere = network(() => Response.json({ detail: "x", code: "not_found", remedy: null }, { status: 400 }))
      yield* send(elsewhere.fetch, fpl("teams/abc/roster"), shadowing(logged))

      assert.strictEqual(response.status, 404)
      assert.isTrue(logged.some((line) => line.includes("league.roster@premier-league-fpl: same as Python")))
      assert.isTrue(logged.some((line) => line.includes("differs from Python at status")))
    }))

  it.effect("carries on with its own answer when the Python app does not answer", () =>
    Effect.gen(function* () {
      const logged: Array<string> = []
      const response = yield* send(refused, fpl("players?search=son"), { ...recorded, env: { ...recorded.env, FO_SHADOW: "true" }, logged })

      assert.strictEqual(response.status, 200)
      assert.isTrue(logged.some((line) => line.includes("the Python app did not answer")))
    }))
})
