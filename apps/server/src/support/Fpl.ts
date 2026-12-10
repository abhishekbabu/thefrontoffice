import { SqliteClient } from "@effect/sql-sqlite-node"
import { DiskCache, FplCache } from "@fo/platforms"
import { AnswerCache, ItemStateCache } from "@fo/storage"
import { DateTime, Layer, Schema } from "effect"
import { readdirSync, readFileSync } from "node:fs"
import { fileURLToPath } from "node:url"
import { stoppedAt } from "./Gateway"

/**
 * The fixtures `scripts/record_fpl_goldens.py` records: one directory a set
 * of cases, each holding its FPL and items caches (every manager, team and
 * league a stand-in) and the Python app's answers over them, at a clock it froze.
 */
const FIXTURES = new URL("../fixtures/fpl/", import.meta.url)

const GoldenFile = Schema.Struct({
  recorded_at: Schema.String,
  entry_id: Schema.Number,
  cases: Schema.Array(
    Schema.Struct({
      endpoint: Schema.String,
      path: Schema.String,
      query: Schema.Record(Schema.String, Schema.Union([Schema.String, Schema.Array(Schema.String)])),
      status: Schema.Number,
      body: Schema.Unknown,
    }),
  ),
})

const readOnly = (filename: string) => SqliteClient.layer({ filename, readonly: true, disableWAL: true })

/** The gateway as one set was recorded: its fixture caches, the entry, and the clock at the instant of recording. */
export const recordedAt = (set: string) => {
  const fixture = new URL(`${set}/`, FIXTURES)
  const golden = Schema.decodeUnknownSync(GoldenFile)(JSON.parse(readFileSync(new URL("golden.json", fixture), "utf8")))
  return {
    golden,
    setup: {
      cache: FplCache.layer(readOnly),
      items: ItemStateCache.layer(readOnly),
      answers: Layer.succeed(AnswerCache, DiskCache.empty("answers")),
      env: {
        FPL_CACHE_DIR: fileURLToPath(new URL("fpl/", fixture)),
        ITEM_STATE_DIR: fileURLToPath(new URL("items/", fixture)),
        FPL_ENTRY_ID: String(golden.entry_id),
      },
      clock: stoppedAt(DateTime.toEpochMillis(DateTime.makeUnsafe(golden.recorded_at))),
    },
  }
}

/** The league reads' fixture, which the gateway's other tests stand on. */
export const recorded = recordedAt("reads").setup

/** Every set recorded. */
export const sets = readdirSync(FIXTURES, { withFileTypes: true })
  .filter((entry) => entry.isDirectory())
  .map((entry) => entry.name)
