import { BunFileSystem, BunHttpServer, BunRuntime } from "@effect/platform-bun"
import { SqliteClient } from "@effect/sql-sqlite-bun"
import { FplCache } from "@fo/platforms"
import { ConfigProvider, Effect, Layer } from "effect"
import { HttpRouter } from "effect/http"
import { AppLive, GatewayHost, GatewayPort } from "./App"

/**
 * The one module that names a runtime. Moving to Node is this file alone:
 * `NodeHttpServer.layerConfig(createServer, …)`, `NodeRuntime.runMain` and
 * `@effect/sql-sqlite-node`.
 */

/** Read-only: the Python app writes the caches while both run (see `DiskCache`). */
const openReadOnly = (filename: string) => SqliteClient.layer({ filename, readonly: true, create: false, disableWAL: true })

/** `.env` beneath the environment, as the Python app reads it: a variable set in the environment wins. */
const DotEnv = ConfigProvider.layerAdd(
  ConfigProvider.fromDotEnv().pipe(Effect.orElseSucceed(() => ConfigProvider.fromUnknown({}))),
).pipe(Layer.provide(BunFileSystem.layer))

const ServerLive = HttpRouter.serve(AppLive).pipe(
  Layer.provide(FplCache.layer(openReadOnly)),
  Layer.provide(BunHttpServer.layerConfig({ hostname: GatewayHost, port: GatewayPort })),
  Layer.provide(DotEnv),
)

BunRuntime.runMain(Layer.launch(ServerLive))
