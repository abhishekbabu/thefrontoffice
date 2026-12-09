import { SqliteClient } from "@effect/sql-sqlite-node"
import { Golden } from "@fo/api"
import { FplCache } from "@fo/platforms"
import { ItemStateCache } from "@fo/storage"
import { assert, describe, it } from "@effect/vitest"
import { DateTime, Effect, Option, Schema } from "effect"
import { readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { network, send, stoppedAt } from "./support/Gateway"

/**
 * The Python app's own answers to every FPL read this server serves, recorded
 * by `scripts/record_fpl_goldens.py` over the fixture caches beside them
 * (every manager, team and league a stand-in), at a clock it froze. Each is
 * asked of this server over the same caches at the same instant, offline, and
 * must come back the same: object keys in any order, numbers within the
 * migration's tolerance, every string exact.
 */
const FIXTURE = new URL("./fixtures/fpl/", import.meta.url)

const Golden_ = Schema.Struct({
  recorded_at: Schema.String,
  entry_id: Schema.Number,
  cases: Schema.Array(
    Schema.Struct({
      endpoint: Schema.String,
      path: Schema.String,
      query: Schema.Record(Schema.String, Schema.String),
      status: Schema.Number,
      body: Schema.Unknown,
    }),
  ),
})

const golden = Schema.decodeUnknownSync(Golden_)(JSON.parse(readFileSync(new URL("golden.json", FIXTURE), "utf8")))

const readOnly = (filename: string) => SqliteClient.layer({ filename, readonly: true, disableWAL: true })

/** The gateway as recorded: the fixture caches, the entry, and the clock at the instant of recording. */
export const recorded = {
  cache: FplCache.layer(readOnly),
  items: ItemStateCache.layer(readOnly),
  env: {
    FPL_CACHE_DIR: fileURLToPath(new URL("fpl/", FIXTURE)),
    ITEM_STATE_DIR: fileURLToPath(new URL("items/", FIXTURE)),
    FPL_ENTRY_ID: String(golden.entry_id),
  },
  clock: stoppedAt(DateTime.toEpochMillis(DateTime.makeUnsafe(golden.recorded_at))),
}

const json = (response: Response) => Effect.promise((): Promise<unknown> => response.json())

const url = (path: string, query: Readonly<Record<string, string>>) => {
  const search = new URLSearchParams(query).toString()
  return `http://gateway.test${path}${search === "" ? "" : `?${search}`}`
}

describe("the Premier League's reads, answered here as the Python app answered them", () => {
  for (const { endpoint, path, query, status, body } of golden.cases) {
    it.effect(`${endpoint} ${path.split("/leagues")[1] ?? "/leagues"} ${JSON.stringify(query)}`, () =>
      Effect.gen(function* () {
        const offline = network(() => new Response("", { status: 599 }))
        const response = yield* send(offline.fetch, new Request(url(path, query)), recorded)
        const answered = yield* json(response)

        assert.strictEqual(response.status, status)
        const parted = Golden.firstDifference(answered, body)
        assert.isTrue(Option.isNone(parted), Option.match(parted, { onNone: () => "", onSome: (d) => `${d.path}: ${JSON.stringify(d.left)} vs Python ${JSON.stringify(d.right)}` }))
        assert.deepStrictEqual(offline.received, [])
      }),
    )
  }
})
