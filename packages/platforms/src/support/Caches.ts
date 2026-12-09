import { NodeFileSystem, NodePath } from "@effect/platform-node-shared"
import { SqliteClient } from "@effect/sql-sqlite-node"
import { DateTime, Effect, Layer, Option } from "effect"
import { cpSync, mkdtempSync, rmSync } from "node:fs"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { CacheWrites, parse } from "../CacheWrites"
import * as DiskCache from "../DiskCache"

/** A cache's database through Node's SQLite, as `Main.ts` opens one through Bun's. */
export const open: DiskCache.Open = (filename, { readonly }) =>
  readonly ? SqliteClient.layer({ filename, readonly: true, disableWAL: true }) : SqliteClient.layer({ filename })

/** Node's file system and paths, which a cache reads the old cache's files through. */
export const NodeLayer = Layer.mergeAll(NodeFileSystem.layer, NodePath.layer)

/** A directory of its own for one test, removed with the scope: holding a copy of `from`, where given. */
export const scratch = (from?: string) =>
  Effect.acquireRelease(
    Effect.sync(() => {
      const directory = mkdtempSync(join(tmpdir(), "fo-cache-"))
      if (from !== undefined) cpSync(from, directory, { recursive: true })
      return directory
    }),
    (directory) => Effect.sync(() => rmSync(directory, { recursive: true, force: true })),
  )

/** The cache named `name` over `directory`, writing what `writes` (a `FO_TS_WRITES` value) gives this server. */
export const cacheIn = (directory: string, writes = "", name = "items") =>
  Effect.gen(function* () {
    const rules = yield* parse(writes)
    return yield* DiskCache.make({ name, directory, open }).pipe(Effect.provideService(CacheWrites, rules))
  }).pipe(Effect.provide(NodeLayer))


/** A cache holding `entries`, every one fresh, that fetches the rest and keeps nothing: a platform client's fake. */
export const holding = (entries: Record<string, unknown>, name = "fpl"): DiskCache.DiskCache => {
  const lookup = (key: string) =>
    Effect.succeed(key in entries ? Option.some({ value: entries[key], storedAt: DateTime.makeUnsafe(0) }) : Option.none())
  return {
    ...DiskCache.empty(name),
    lookup,
    cached: (key, _ttl, fetch) =>
      Effect.flatMap(lookup(key), (hit) => (Option.isSome(hit) ? Effect.succeed(hit.value.value) : fetch)),
  }
}
