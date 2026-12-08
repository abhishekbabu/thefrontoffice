import { Api } from "@fo/api"
import { Config, Effect, Layer } from "effect"
import { FetchHttpClient } from "effect/http"
import { HttpApiBuilder } from "effect/http-api"
import { ProxyLive } from "./Proxy"
import { Upstream } from "./Upstream"

/** The port the gateway listens on: `FO_GATEWAY_PORT`, 8100 by default, so it never takes the Python app's 8000. */
export const GatewayPort = Config.Port("FO_GATEWAY_PORT").pipe(Config.withDefault(8100))

/** The interface it listens on: `FO_GATEWAY_HOST`, this machine only by default. */
export const GatewayHost = Config.String("FO_GATEWAY_HOST").pipe(Config.withDefault("127.0.0.1"))

export const HealthLive = HttpApiBuilder.group(Api, "health", (handlers) =>
  handlers.handle("health", () => Effect.succeed({ status: "ok" as const })),
)

/**
 * A redirect the Python app answers goes back to the browser as it was sent,
 * rather than being followed here and served from the wrong URL.
 */
const Unfollowed = Layer.succeed(FetchHttpClient.RequestInit, { redirect: "manual" })

/**
 * Every route the server answers, with nothing tied to a runtime: `Main.ts`
 * serves it on Bun, and the tests hand it requests directly.
 */
export const AppLive = Layer.mergeAll(HttpApiBuilder.layer(Api).pipe(Layer.provide(HealthLive)), ProxyLive).pipe(
  Layer.provide(Upstream.layer),
  Layer.provide(FetchHttpClient.layer),
  Layer.provide(Unfollowed),
)
