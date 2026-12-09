import { NodeFileSystem, NodePath } from "@effect/platform-node-shared"
import { SqliteClient } from "@effect/sql-sqlite-node"
import { CacheWrites, DiskCache } from "@fo/platforms"
import { Effect, Layer } from "effect"
import { cpSync, mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"

/** The anonymised rows `scripts/record_store_rows.py` copied from real stores. */
export const FIXTURE = join(import.meta.dirname, "..", "fixtures", "stores")

export const open: DiskCache.Open = (filename, { readonly }) =>
  readonly ? SqliteClient.layer({ filename, readonly: true, disableWAL: true }) : SqliteClient.layer({ filename })

/** A directory of its own for one test, removed with the scope: holding a copy of `from`, where given. */
export const scratch = (from?: string) =>
  Effect.acquireRelease(
    Effect.sync(() => {
      const directory = mkdtempSync(join(tmpdir(), "fo-store-"))
      if (from !== undefined) cpSync(from, directory, { recursive: true })
      return directory
    }),
    (directory) => Effect.sync(() => rmSync(directory, { recursive: true, force: true })),
  )

/** The cache named `name` over `directory`, writing what `writes` (a `FO_TS_WRITES` value) gives this server. */
export const cacheIn = (directory: string, writes = "", name = "items") =>
  Effect.gen(function* () {
    const rules = yield* CacheWrites.parse(writes)
    return yield* DiskCache.make({ name, directory, open }).pipe(Effect.provideService(CacheWrites.CacheWrites, rules))
  }).pipe(Effect.provide(Layer.mergeAll(NodeFileSystem.layer, NodePath.layer)))
