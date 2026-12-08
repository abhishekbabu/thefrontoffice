import { Api } from "@fo/api"
import { PremierLeague } from "@fo/competitions"
import { NotConfiguredError } from "@fo/domain"
import { FplClient } from "@fo/platforms"
import { Config, Effect, Layer, Option } from "effect"
import { FetchHttpClient } from "effect/http"
import { HttpApiBuilder } from "effect/http-api"
import { failure } from "./Failures"
import { PortMatrix } from "./PortMatrix"
import { Proxy, ProxyLive } from "./Proxy"

/** The port the gateway listens on: `FO_GATEWAY_PORT`, 8100 by default, so it never takes the Python app's 8000. */
export const GatewayPort = Config.Port("FO_GATEWAY_PORT").pipe(Config.withDefault(8100))

/** The interface it listens on: `FO_GATEWAY_HOST`, this machine only by default. */
export const GatewayHost = Config.String("FO_GATEWAY_HOST").pipe(Config.withDefault("127.0.0.1"))

export const HealthLive = HttpApiBuilder.group(Api, "health", (handlers) =>
  handlers.handle("health", () => Effect.succeed({ status: "ok" as const })),
)

/**
 * The FPL manager whose leagues these are: `FPL_ENTRY_ID`, read per request
 * because the Python app's Settings page can change it while both run.
 */
const fplEntry = Config.option(Config.Int("FPL_ENTRY_ID")).pipe(
  Effect.orElseSucceed(() => Option.none<number>()),
  Effect.flatMap(
    Option.match({
      onNone: () =>
        Effect.fail(new NotConfiguredError({ what: "FPL (Fantasy Premier League)", requires: "FPL_ENTRY_ID" })),
      onSome: Effect.succeed,
    }),
  ),
)

export const TeamsLive = HttpApiBuilder.group(
  Api,
  "teams",
  Effect.fnUntraced(function* (handlers) {
    const matrix = yield* PortMatrix
    const proxy = yield* Proxy
    const fpl = yield* FplClient
    return handlers.handle("teams", ({ params, request }) =>
      matrix.serves("teams", params.key)
        ? Effect.flatMap(fplEntry, (entryId) => PremierLeague.teams(entryId, params.league_id)).pipe(
            Effect.provideService(FplClient, fpl),
            Effect.catch((error) => Effect.succeed(failure(error))),
          )
        : proxy.forward(request),
    )
  }),
)

/**
 * Every route the server answers, with nothing tied to a runtime: `Main.ts`
 * serves it on Bun, and the tests hand it requests directly. It needs the FPL
 * cache's database, which is the runtime's to open.
 */
export const AppLive = Layer.mergeAll(
  HttpApiBuilder.layer(Api).pipe(Layer.provide([HealthLive, TeamsLive])),
  ProxyLive,
).pipe(
  Layer.provide(PortMatrix.layer),
  Layer.provide(Proxy.layer),
  Layer.provide(FplClient.layer),
  Layer.provide(FetchHttpClient.layer),
)
