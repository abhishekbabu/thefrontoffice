import { BunFileSystem, BunHttpServer, BunPath, BunRuntime } from "@effect/platform-bun"
import { SqliteClient } from "@effect/sql-sqlite-bun"
import { CacheWrites, type DiskCache, FplCache } from "@fo/platforms"
import { ConfigProvider, Effect, Layer } from "effect"
import { HttpRouter } from "effect/http"
import { AppLive, GatewayHost, GatewayPort } from "./App"

/**
 * The one module that names a runtime. Moving to Node is this file alone:
 * `NodeHttpServer.layerConfig(createServer, …)`, `NodeRuntime.runMain` and
 * `@effect/sql-sqlite-node`.
 */

/**
 * A cache's database through Bun's SQLite: read-only unless `FO_TS_WRITES`
 * hands this server keys in it (see `DiskCache`), and then in WAL as Python's is.
 */
const open: DiskCache.Open = (filename, { readonly }) =>
  readonly ? SqliteClient.layer({ filename, readonly: true, create: false, disableWAL: true }) : SqliteClient.layer({ filename })

/** `.env` beneath the environment, as the Python app reads it: a variable set in the environment wins. */
const DotEnv = ConfigProvider.layerAdd(
  ConfigProvider.fromDotEnv().pipe(Effect.orElseSucceed(() => ConfigProvider.fromUnknown({}))),
).pipe(Layer.provide(BunFileSystem.layer))

const ServerLive = HttpRouter.serve(AppLive).pipe(
  Layer.provide(FplCache.layer(open)),
  Layer.provide(CacheWrites.layerConfig),
  Layer.provide(BunHttpServer.layerConfig({ hostname: GatewayHost, port: GatewayPort })),
  Layer.provide([BunFileSystem.layer, BunPath.layer]),
  Layer.provide(DotEnv),
)

BunRuntime.runMain(Layer.launch(ServerLive))
