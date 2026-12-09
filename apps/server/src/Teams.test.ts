import { SqliteClient } from "@effect/sql-sqlite-node"
import { ErrorBody } from "@fo/api"
import { FplCache } from "@fo/platforms"
import { assert, describe, it } from "@effect/vitest"
import { DateTime, Effect, Schema } from "effect"
import { readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { network, refused, send, stoppedAt } from "./support/Gateway"

/**
 * The Python app's own answers, recorded by `scripts/record_fpl_teams.py` over
 * the fixture cache beside them, with every name and id a stand-in.
 */
const FIXTURE = new URL("./fixtures/fpl-teams/", import.meta.url)

const Golden = Schema.Struct({
  recorded_at: Schema.String,
  entry_id: Schema.Number,
  cases: Schema.Array(Schema.Struct({ request: Schema.String, status: Schema.Number, body: Schema.Unknown })),
})

const golden = Schema.decodeUnknownSync(Golden)(JSON.parse(readFileSync(new URL("golden.json", FIXTURE), "utf8")))

/** The fixture cache, opened read-only through Node's SQLite, as Main.ts opens Python's through Bun's. */
const fixtureCache = FplCache.layer((filename) => SqliteClient.layer({ filename, readonly: true, disableWAL: true }))

/** The gateway as recorded: the fixture cache, the entry, and the clock at the instant of recording. */
const recorded = {
  cache: fixtureCache,
  env: { FPL_CACHE_DIR: fileURLToPath(new URL("cache/", FIXTURE)), FPL_ENTRY_ID: String(golden.entry_id) },
  clock: stoppedAt(DateTime.toEpochMillis(DateTime.makeUnsafe(golden.recorded_at))),
}

const json = (response: Response) => Effect.promise((): Promise<unknown> => response.json())

/** A v1 league path as the contract addresses it: `premier-league-fpl` is competition `premier-league` on `fpl`. */
const v2 = (path: string) =>
  path.replace(/^\/api\/competitions\/(.+)-([a-z]+)\/leagues\//, "/api/competitions/$1/platforms/$2/leagues/")

const teamsOf = (league: string) =>
  new Request(`http://gateway.test${v2(`/api/competitions/premier-league-fpl/leagues/${league}/teams`)}`)

describe("an FPL league's teams, answered here", () => {
  for (const { request, status, body } of golden.cases) {
    it.effect(`answers ${request} as the Python app did, from its cache alone`, () =>
      Effect.gen(function* () {
        const offline = network(() => new Response("", { status: 599 }))
        const response = yield* send(offline.fetch, new Request(`http://gateway.test${v2(request)}`), recorded)

        assert.strictEqual(response.status, status)
        assert.deepStrictEqual(yield* json(response), body)
        assert.deepStrictEqual(offline.received, [])
      }),
    )
  }

  it.effect("goes to FPL for what the cache holds no longer, as Python would", () =>
    Effect.gen(function* () {
      const later = { ...recorded, clock: stoppedAt(recorded.clock.currentTimeMillisUnsafe() + 11 * 60_000) }
      const response = yield* send(refused, teamsOf("1"), later)
      const body = yield* Effect.flatMap(json(response), Schema.decodeUnknownEffect(ErrorBody))

      assert.strictEqual(response.status, 503)
      assert.strictEqual(body.code, "platform_unavailable")
      assert.strictEqual(body.remedy?.action, "retry")
    }),
  )

  it.effect("names what to set when no FPL entry is configured", () =>
    Effect.gen(function* () {
      const response = yield* send(refused, teamsOf("1"), {
        ...recorded,
        env: { FPL_CACHE_DIR: recorded.env.FPL_CACHE_DIR },
      })
      const body = yield* Effect.flatMap(json(response), Schema.decodeUnknownEffect(ErrorBody))

      assert.strictEqual(response.status, 409)
      assert.strictEqual(body.code, "not_configured")
      assert.include(body.detail, "FPL_ENTRY_ID")
      assert.strictEqual(body.remedy?.action, "settings")
    }),
  )

  it.effect("reads an entry id that is not a number as none set", () =>
    Effect.gen(function* () {
      const response = yield* send(refused, teamsOf("1"), {
        ...recorded,
        env: { ...recorded.env, FPL_ENTRY_ID: "abc" },
      })
      assert.strictEqual(response.status, 409)
    }),
  )

  it.effect("says so when FPL has no such entry", () =>
    Effect.gen(function* () {
      const missing = network(() => new Response("", { status: 404 }))
      const response = yield* send(missing.fetch, teamsOf("1"), { env: { FPL_ENTRY_ID: "1001" } })
      const body = yield* Effect.flatMap(json(response), Schema.decodeUnknownEffect(ErrorBody))

      assert.strictEqual(response.status, 400)
      assert.strictEqual(body.code, "error")
      assert.strictEqual(body.detail, "No FPL entry with id 1001.")
    }),
  )

  it.effect("leaves the request to the Python app when the port matrix does not list it", () =>
    Effect.gen(function* () {
      const python = network(() => Response.json([]))
      yield* send(python.fetch, teamsOf("1"), { ...recorded, env: { ...recorded.env, FO_PORTED: "none" } })

      assert.deepStrictEqual(
        python.received.map(({ url }) => url),
        ["http://127.0.0.1:8000/api/competitions/premier-league-fpl/leagues/1/teams"],
      )
    }),
  )

  it.effect("leaves another competition's teams to the Python app", () =>
    Effect.gen(function* () {
      const python = network(() => Response.json([]))
      yield* send(
        python.fetch,
        new Request("http://gateway.test/api/competitions/nfl/platforms/sleeper/leagues/7/teams"),
        recorded,
      )

      assert.strictEqual(python.received.length, 1)
    }),
  )

  it.effect("reads a cache directory nothing has written to as empty, not as a server that cannot start", () =>
    Effect.gen(function* () {
      const response = yield* send(refused, teamsOf("1"), {
        ...recorded,
        env: { ...recorded.env, FPL_CACHE_DIR: fileURLToPath(new URL("missing/", FIXTURE)) },
      })

      assert.strictEqual(response.status, 503)
    }),
  )
})
