import { ErrorBody, Remedy } from "@fo/api"
import { Effect } from "effect"
import {
  HttpBody,
  HttpClient,
  HttpClientError,
  HttpClientRequest,
  HttpMethod,
  HttpRouter,
  type HttpServerRequest,
  HttpServerResponse,
} from "effect/http"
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

const failure = (status: number, body: ErrorBody) => HttpServerResponse.jsonUnsafe(body, { status })

/**
 * The Python app did not answer at all. Its own failures are answers, and pass
 * through untouched; this is the one the client could not otherwise read.
 */
const unavailable = (error: HttpClientError.HttpClientError) =>
  failure(
    503,
    new ErrorBody({
      detail: `The Python app is not responding (${error.reason.message}). Usually clears in a few minutes.`,
      code: "platform_unavailable",
      remedy: new Remedy({ action: "retry", label: "Try again", url: "", platform: "", command: "" }),
    }),
  )

/** Forward one request to `upstream` and stream its answer back: status, headers and body as sent. */
export const forward = (client: HttpClient.HttpClient, upstream: string) =>
  Effect.fnUntraced(function* (request: HttpServerRequest.HttpServerRequest) {
    const path = pathAndQuery(request.originalUrl)
    if (!HttpMethod.isHttpMethod(request.method)) {
      return failure(
        405,
        new ErrorBody({ detail: `Nothing answers to ${request.method} ${path}.`, code: "not_found", remedy: null }),
      )
    }
    const headers = passing(request.headers, HOP_BY_HOP)
    const body = HttpMethod.hasBody(request.method)
      ? HttpBody.stream(request.stream, headers["content-type"])
      : HttpBody.empty
    const response = yield* client.execute(
      HttpClientRequest.make(request.method)(`${upstream}${path}`, { headers, body }),
    )
    return HttpServerResponse.stream(response.stream, {
      status: response.status,
      headers: passing(response.headers, DECODED),
    })
  }, Effect.catchTag("HttpClientError", (error) => Effect.succeed(unavailable(error))))

/**
 * Every `/api/*` request no ported route answers goes to the Python app. The
 * router prefers a static path, so a route the API declares always wins.
 */
export const ProxyLive = HttpRouter.use(
  Effect.fnUntraced(function* (router) {
    const upstream = yield* Upstream
    const client = yield* HttpClient.HttpClient
    yield* router.add("*", "/api/*", forward(client, upstream.url))
  }),
)
