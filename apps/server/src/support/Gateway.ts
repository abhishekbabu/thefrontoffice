import { FplCache, NO_WAIT, RetryPolicy } from "@fo/platforms"
import { DiskCache } from "@fo/platforms"
import { NodeFileSystem, NodePath } from "@effect/platform-node-shared"
import { Clock, type Config, ConfigProvider, Effect, type FileSystem, Layer, type Path } from "effect"
import { type Etag, FetchHttpClient, type HttpPlatform, HttpRouter, HttpServer } from "effect/http"
import { AppLive } from "../App"

/** One request as the network received it. */
export interface Received {
  readonly url: string
  readonly method: string
  readonly headers: Headers
  readonly body: string
  readonly redirect: RequestInit["redirect"]
}

/**
 * The network, played by a `fetch` that records what reached it and answers
 * with `answer`, so no test opens a socket.
 */
export const network = (answer: (received: Received) => Response) => {
  const received: Array<Received> = []
  const fetch = async (input: string | URL | Request, init?: RequestInit) => {
    const request = new Request(input, init)
    const seen = {
      url: request.url,
      method: request.method,
      headers: request.headers,
      body: await request.text(),
      redirect: init?.redirect,
    }
    received.push(seen)
    return answer(seen)
  }
  return { received, fetch }
}

/** A network where nothing answers. */
export const refused = async (): Promise<Response> => {
  throw new TypeError("Unable to connect. Is the computer able to access the url?")
}

/** A clock stopped at `millis`, for a cache whose entries must read as fresh whenever the test runs. */
export const stoppedAt = (millis: number): Clock.Clock => ({
  currentTimeMillisUnsafe: () => millis,
  currentTimeMillis: Effect.succeed(millis),
  currentTimeNanosUnsafe: () => BigInt(millis) * 1_000_000n,
  currentTimeNanos: Effect.succeed(BigInt(millis) * 1_000_000n),
  monotonicTimeNanosUnsafe: () => process.hrtime.bigint(),
  monotonicTimeNanos: Effect.sync(() => process.hrtime.bigint()),
  sleep: () => Effect.void,
})

export interface Setup {
  readonly env?: Record<string, string>
  readonly cache?: Layer.Layer<FplCache, Config.ConfigError, FileSystem.FileSystem | Path.Path>
  readonly clock?: Clock.Clock
  /** The file system and HTTP platform: none by default, a real one for serving files. */
  readonly services?: Layer.Layer<Path.Path | HttpPlatform.HttpPlatform | FileSystem.FileSystem | Etag.Generator>
}

/**
 * Send `request` to the gateway, everything it reaches over the network
 * answered by `fetch`, its configuration read from `env` alone, and FPL's
 * cache `cache` (empty by default).
 */
export const send = (fetch: typeof globalThis.fetch, request: Request, setup: Setup = {}) =>
  Effect.acquireUseRelease(
    Effect.sync(() =>
      HttpRouter.toWebHandler(
        AppLive.pipe(
          Layer.provide(setup.cache ?? Layer.succeed(FplCache, DiskCache.empty("fpl"))),
          Layer.provide(
            setup.services ? [setup.services] : [HttpServer.layerServices, NodeFileSystem.layer, NodePath.layer],
          ),
          Layer.provide(Layer.succeed(FetchHttpClient.Fetch, fetch)),
          Layer.provide(Layer.succeed(RetryPolicy, NO_WAIT)),
          Layer.provide(setup.clock ? Layer.succeed(Clock.Clock, setup.clock) : Layer.empty),
          Layer.provide(ConfigProvider.layer(ConfigProvider.fromUnknown(setup.env ?? {}))),
        ),
        { disableLogger: true },
      ),
    ),
    ({ handler }) => Effect.promise(() => handler(request)),
    ({ dispose }) => Effect.promise(dispose),
  )
