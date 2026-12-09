import { PlatformUnavailableError, Remedy } from "@fo/domain"
import { Context, Effect, Layer } from "effect"
import { HttpBody, HttpClient, HttpClientRequest, type HttpMethod } from "effect/http"
import { Upstream } from "./Upstream"

/** One call of a Python (v1) route, as a v2 endpoint translates to it. */
export interface V1Request {
  readonly method: HttpMethod.HttpMethod
  /** The path, each segment already encoded (`v1Path`). */
  readonly path: string
  /** Repeated keys for an array, as FastAPI reads `list[str]`; an `undefined` value is left out. */
  readonly query?: Readonly<Record<string, string | number | boolean | ReadonlyArray<string> | undefined>>
  /** Sent as JSON. */
  readonly body?: unknown
}

/** What the Python app answered: its status, headers and body, parsed where it is JSON. */
export interface V1Response {
  readonly status: number
  readonly headers: Readonly<Record<string, string>>
  readonly body: unknown
}

/** A v1 path from its segments, each encoded so an id with a slash stays one segment. */
export const v1Path = (...segments: ReadonlyArray<string | number>): string =>
  `/${segments.map((segment) => encodeURIComponent(String(segment))).join("/")}`

/** Where a league's v1 routes live: the flat `nba-yahoo` key the Python app still reads. */
export const v1League = (params: {
  readonly competition: string
  readonly platform: string
  readonly league_id: string
}) => ["api", "competitions", `${params.competition}-${params.platform}`, "leagues", params.league_id] as const

const RETRY = Remedy.make({ action: "retry", label: "Try again", url: "", platform: "", command: "" })

const urlParams = (query: V1Request["query"] = {}) =>
  Object.entries(query).flatMap(([name, value]): Array<[string, string]> =>
    value === undefined
      ? []
      : Array.isArray(value)
        ? value.map((item: string) => [name, item])
        : [[name, String(value)]],
  )

/** JSON as sent, or the text itself where it is not JSON after all. */
const parsed = (text: string): unknown => {
  try {
    return JSON.parse(text)
  } catch {
    return text
  }
}

/** The Python app, called the way each v2 endpoint's translation says. */
export class V1 extends Context.Service<
  V1,
  { readonly call: (request: V1Request) => Effect.Effect<V1Response, PlatformUnavailableError> }
>()("@fo/server/V1") {
  static readonly layer = Layer.effect(
    V1,
    Effect.gen(function* () {
      const upstream = yield* Upstream
      const client = yield* HttpClient.HttpClient
      return {
        call: Effect.fnUntraced(
          function* (request: V1Request) {
            const sent = HttpClientRequest.make(request.method)(`${upstream.url}${request.path}`, {
              urlParams: urlParams(request.query),
              body: request.body === undefined ? HttpBody.empty : HttpBody.jsonUnsafe(request.body),
              acceptJson: true,
            })
            const response = yield* client.execute(sent)
            const text = yield* response.text
            const json = response.headers["content-type"]?.includes("json") ?? false
            return { status: response.status, headers: response.headers, body: json ? parsed(text) : text }
          },
          // The Python app did not answer at all: the one failure the client could not otherwise read.
          Effect.catchTag("HttpClientError", (error) =>
            Effect.fail(
              new PlatformUnavailableError({
                detail: `The Python app is not responding (${error.reason.message}). Usually clears in a few minutes.`,
                remedy: RETRY,
              }),
            ),
          ),
        ),
      }
    }),
  ).pipe(Layer.provide(Upstream.layer))
}
