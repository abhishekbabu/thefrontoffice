import { Api } from "@fo/api"
import { Config, Effect, FileSystem, Layer, Path } from "effect"
import { FetchHttpClient, HttpPlatform, HttpRouter, HttpStaticServer } from "effect/http"
import { HttpApiBuilder, HttpApiScalar } from "effect/http-api"
import {
  FreeAgentsLive,
  LeagueLive,
  LeaguesLive,
  MarksLive,
  MovesLive,
  PlatformsLive,
  PlayersLive,
  SeasonLive,
  SettingsLive,
  SystemLive,
  TradesLive,
  WeekLive,
} from "./Handlers"
import { AiLive } from "./Ai"
import { Chats } from "./Chats"
import { ChatLive, JudgmentLive } from "./Conversations"
import { MiddlewareLive } from "./Middleware"
import { PortMatrix } from "./PortMatrix"
import { Proxy, ProxyLive } from "./Proxy"
import { Kept } from "./Kept"
import { Registry } from "./Registry"
import { Relay } from "./Relay"
import { Serve } from "./Serve"
import { V1 } from "./V1"

/** The port the gateway listens on: `FO_GATEWAY_PORT`, 8100 by default, so it never takes the Python app's 8000. */
export const GatewayPort = Config.Port("FO_GATEWAY_PORT").pipe(Config.withDefault(8100))

/** The interface it listens on: `FO_GATEWAY_HOST`, this machine only by default. */
export const GatewayHost = Config.String("FO_GATEWAY_HOST").pipe(Config.withDefault("127.0.0.1"))

/** The built UI: `FO_WEB_DIST`, `web/dist` from where the server starts by default. */
const WebDist = Config.String("FO_WEB_DIST").pipe(Config.withDefault("web/dist"))

/**
 * The built UI, every path not under `/api` answered with its file or, failing
 * that, `index.html` (the client owns routing). A path is resolved within the
 * directory, so `..%2F` cannot climb out of it to `.env`. Without a build
 * (development, and the API under test) nothing is served, as in the Python app.
 */
export const StaticLive = Layer.unwrap(
  Effect.gen(function* () {
    const fs = yield* FileSystem.FileSystem
    const path = yield* Path.Path
    const root = path.resolve(yield* WebDist)
    const built = yield* fs.exists(path.join(root, "index.html")).pipe(Effect.orElseSucceed(() => false))
    if (!built) {
      yield* Effect.logInfo(`${root} not built; serving the API only. \`just web-build\` builds it.`)
      return Layer.empty
    }
    const files = yield* HttpStaticServer.make({ root })
    const platform = yield* HttpPlatform.HttpPlatform
    const index = platform.fileResponse(path.join(root, "index.html"))
    // Not the static server's own `spa`: it falls back only for a path with no
    // extension, and a league's address has dots in it (`/nba-yahoo/478.l.1/week`).
    return HttpRouter.use((router) => router.add("GET", "/*", files.pipe(Effect.catch(() => index))))
  }),
)

const HandlersLive = Layer.mergeAll(
  SystemLive,
  SettingsLive,
  PlatformsLive,
  LeaguesLive,
  MarksLive,
  LeagueLive,
  PlayersLive,
  WeekLive,
  FreeAgentsLive,
  SeasonLive,
  MovesLive,
  TradesLive,
  JudgmentLive,
  ChatLive,
)

/**
 * Every route the server answers, with nothing tied to a runtime: `Main.ts`
 * serves it on Bun, and the tests hand it requests directly. The contract
 * (`@fo/api`) first, its OpenAPI at `/api/openapi.json` and its reference at
 * `/api/docs`; any other `/api/*` request (the v1 routes the web and saved
 * bookmarks still call) goes to the Python app as it is; anything else is the UI.
 * It needs the FPL cache's and the items cache's databases, which are the
 * runtime's to open.
 */
export const AppLive = Layer.mergeAll(
  HttpApiBuilder.layer(Api, { openapiPath: "/api/openapi.json" }).pipe(
    Layer.provide(HandlersLive),
    Layer.provide(MiddlewareLive),
  ),
  HttpApiScalar.layer(Api, { path: "/api/docs" }),
  ProxyLive,
  StaticLive,
).pipe(
  Layer.provide(Serve.layer),
  Layer.provide([PortMatrix.layer, Proxy.layer, Registry.layer, Chats.layer(), AiLive]),
  Layer.provideMerge(Kept.layer),
  Layer.provide(Relay.layer),
  Layer.provide(V1.layer),
  Layer.provide(FetchHttpClient.layer),
)
