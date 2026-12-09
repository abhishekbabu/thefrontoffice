import { Context, Effect, Layer } from "effect"
import {
  FetchHttpClient,
  HttpBody,
  HttpClient,
  HttpClientRequest,
  HttpMethod,
  HttpRouter,
  type HttpServerRequest,
  HttpServerResponse,
} from "effect/http"
import { failure } from "./Failures"
import { Upstream } from "./Upstream"

/** Headers that describe one connection, not the message, so they never cross a proxy (RFC 9110 §7.6.1). */
const HOP_BY_HOP = new Set([
  "connection",
  "keep-alive",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
  "host",
])

/**
 * Also dropped from the answer: fetch has already decoded a compressed body, so
 * its encoding and length describe bytes this server never sends.
 */
const DECODED = new Set([...HOP_BY_HOP, "content-encoding", "content-length"])

const passing = (headers: Readonly<Record<string, string>>, dropped: ReadonlySet<string>) =>
  Object.fromEntries(Object.entries(headers).filter(([name]) => !dropped.has(name)))

/** The path and query of a request URL, whether the runtime hands over an absolute URL or only its path. */
export const pathAndQuery = (url: string): string => {
  const parsed = new URL(url, "http://gateway.invalid")
  return `${parsed.pathname}${parsed.search}`
}

/**
 * A redirect the Python app answers goes back to the browser as it was sent,
 * rather than being followed here and served from the wrong URL. Given per
 * request: a `RequestInit` layer would be shared with every other fetch client,
 * since layers are memoised by identity and `FetchHttpClient.layer` is one value.
 */
const UNFOLLOWED: RequestInit = { redirect: "manual" }

/**
 * Forward one request to `upstream`, at `path` where given (else its own path
 * and query), and stream its answer back: status, headers and body as sent.
 */
const forward = (client: HttpClient.HttpClient, upstream: string) =>
  Effect.fnUntraced(
    function* (request: HttpServerRequest.HttpServerRequest, at?: string) {
      const path = at ?? pathAndQuery(request.originalUrl)
      if (!HttpMethod.isHttpMethod(request.method)) {
        return failure({ code: "not_found", detail: `Nothing answers to ${request.method} ${path}.` }, 405)
      }
      const headers = passing(request.headers, HOP_BY_HOP)
      const body = HttpMethod.hasBody(request.method)
        ? HttpBody.stream(request.stream, headers["content-type"])
        : HttpBody.empty
      const response = yield* client
        .execute(HttpClientRequest.make(request.method)(`${upstream}${path}`, { headers, body }))
        .pipe(Effect.provideService(FetchHttpClient.RequestInit, UNFOLLOWED))
      return HttpServerResponse.stream(response.stream, {
        status: response.status,
        headers: passing(response.headers, DECODED),
      })
    },
    // The Python app did not answer at all. Its own failures are answers, and
    // pass through untouched; this is the one the client could not otherwise read.
    Effect.catchTag("HttpClientError", (error) =>
      Effect.succeed(
        failure({
          code: "platform_unavailable",
          detail: `The Python app is not responding (${error.reason.message}). Usually clears in a few minutes.`,
        }),
      ),
    ),
  )

/** The Python app behind this server: whatever it has not ported, and any pair the port matrix leaves there. */
export class Proxy extends Context.Service<
  Proxy,
  {
    readonly forward: (
      request: HttpServerRequest.HttpServerRequest,
      path?: string,
    ) => Effect.Effect<HttpServerResponse.HttpServerResponse>
  }
>()("@fo/server/Proxy") {
  static readonly layer = Layer.effect(
    Proxy,
    Effect.gen(function* () {
      const upstream = yield* Upstream
      const client = yield* HttpClient.HttpClient
      return { forward: forward(client, upstream.url) }
    }),
  ).pipe(Layer.provide(Upstream.layer))
}

/**
 * Every `/api/*` request no ported route answers goes to the Python app. The
 * router prefers a declared path, so a route the API lists always wins.
 */
export const ProxyLive = HttpRouter.use(
  Effect.fnUntraced(function* (router) {
    const proxy = yield* Proxy
    yield* router.add("*", "/api/*", (request) => proxy.forward(request))
  }),
)
