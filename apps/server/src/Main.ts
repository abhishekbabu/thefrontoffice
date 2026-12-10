import { BunFileSystem, BunHttpServer, BunPath, BunRuntime } from "@effect/platform-bun"
import { SqliteClient } from "@effect/sql-sqlite-bun"
import { Telemetry } from "@fo/config"
import { type DiskCache, FplCache } from "@fo/platforms"
import { AnswerCache, ItemStateCache } from "@fo/storage"
import { ConfigProvider, Effect, Layer } from "effect"
import { FetchHttpClient, HttpRouter } from "effect/http"
import { AppLive, GatewayHost, GatewayPort } from "./App"
import { WritesLive } from "./PortMatrix"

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
  readonly
    ? SqliteClient.layer({ filename, readonly: true, create: false, disableWAL: true })
    : SqliteClient.layer({ filename })

/** `.env` beneath the environment, as the Python app reads it: a variable set in the environment wins. */
const DotEnv = ConfigProvider.layerAdd(
  ConfigProvider.fromDotEnv().pipe(Effect.orElseSucceed(() => ConfigProvider.fromUnknown({}))),
).pipe(Layer.provide(BunFileSystem.layer))

const ServerLive = HttpRouter.serve(AppLive).pipe(
  Layer.provide([FplCache.layer(open), ItemStateCache.layer(open), AnswerCache.layer(open)]),
  Layer.provide(WritesLive),
  // Spans and logs to Logfire where LOGFIRE_TOKEN is set; nothing at all where it is not.
  Layer.provide(Telemetry.layer("front-office-gateway").pipe(Layer.provide(FetchHttpClient.layer))),
  Layer.provide(BunHttpServer.layerConfig({ hostname: GatewayHost, port: GatewayPort })),
  Layer.provide([BunFileSystem.layer, BunPath.layer]),
  Layer.provide(DotEnv),
)

BunRuntime.runMain(Layer.launch(ServerLive))
