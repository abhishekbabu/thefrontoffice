import { BunHttpServer, BunRuntime } from "@effect/platform-bun"
import { Layer } from "effect"
import { HttpRouter } from "effect/http"
import { AppLive, GatewayHost, GatewayPort } from "./App"

/**
 * The one module that names a runtime. Moving to Node is this file alone:
 * `NodeHttpServer.layerConfig(createServer, …)` and `NodeRuntime.runMain`.
 */
const ServerLive = HttpRouter.serve(AppLive).pipe(
  Layer.provide(BunHttpServer.layerConfig({ hostname: GatewayHost, port: GatewayPort })),
)

BunRuntime.runMain(Layer.launch(ServerLive))
