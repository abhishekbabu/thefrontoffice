import { ErrorBody } from "@fo/api"
import { assert, describe, it } from "@effect/vitest"
import { ConfigProvider, Effect, Layer, Schema } from "effect"
import { FetchHttpClient, HttpRouter, HttpServer } from "effect/http"
import { AppLive } from "./App"
import { pathAndQuery } from "./Proxy"

/** One request as the Python app received it. */
interface Received {
  readonly url: string
  readonly method: string
  readonly headers: Headers
  readonly body: string
  readonly redirect: RequestInit["redirect"]
}

/**
 * The Python app, played by a `fetch` that records what reached it and answers
 * with `answer`, so no test opens a socket.
 */
const upstream = (answer: (received: Received) => Response) => {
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

const refused = async (): Promise<Response> => {
  throw new TypeError("Unable to connect. Is the computer able to access the url?")
}

/** Send `request` to the app, its Python app reached through `fetch` and its configuration read from `env`. */
const send = (fetch: typeof globalThis.fetch, request: Request, env: Record<string, string> = {}) =>
  Effect.acquireUseRelease(
    Effect.sync(() =>
      HttpRouter.toWebHandler(
        AppLive.pipe(
          Layer.provide(HttpServer.layerServices),
          Layer.provide(Layer.succeed(FetchHttpClient.Fetch, fetch)),
          Layer.provide(ConfigProvider.layer(ConfigProvider.fromUnknown(env))),
        ),
        { disableLogger: true },
      ),
    ),
    ({ handler }) => Effect.promise(() => handler(request)),
    ({ dispose }) => Effect.promise(dispose),
  )

const text = (response: Response) => Effect.promise(() => response.text())

const errorBody = (response: Response) =>
  Effect.flatMap(
    Effect.promise(() => response.json()),
    Schema.decodeUnknownEffect(ErrorBody),
  )

const ok = (body: string, init?: ResponseInit) => () => new Response(body, init)

describe("the gateway", () => {
  it.effect("answers its health check itself, asking the Python app nothing", () =>
    Effect.gen(function* () {
      const python = upstream(ok("unexpected"))
      const response = yield* send(python.fetch, new Request("http://gateway.test/api/health"))

      assert.strictEqual(response.status, 200)
      assert.deepStrictEqual(JSON.parse(yield* text(response)), { status: "ok" })
      assert.strictEqual(python.received.length, 0)
    }))

  it.effect("forwards any other API request to the Python app, path and query intact", () =>
    Effect.gen(function* () {
      const python = upstream(ok("[]", { headers: { "content-type": "application/json" } }))
      yield* send(python.fetch, new Request("http://gateway.test/api/competitions?season=2026&x=a%20b"))

      assert.deepStrictEqual(
        python.received.map(({ url, method }) => [url, method]),
        [["http://127.0.0.1:8000/api/competitions?season=2026&x=a%20b", "GET"]],
      )
    }))

  it.effect("reaches the Python app wherever FO_PYTHON_URL says", () =>
    Effect.gen(function* () {
      const python = upstream(ok("{}"))
      yield* send(python.fetch, new Request("http://gateway.test/api/settings"), {
        FO_PYTHON_URL: "http://python.test:9001/",
      })

      assert.strictEqual(python.received[0]?.url, "http://python.test:9001/api/settings")
    }))

  it.effect("passes the request's body and headers on, but not those that belong to one connection", () =>
    Effect.gen(function* () {
      const python = upstream(ok("{}"))
      yield* send(
        python.fetch,
        new Request("http://gateway.test/api/chats", {
          method: "POST",
          body: JSON.stringify({ question: "start Tatum?" }),
          headers: { "content-type": "application/json", "x-trace": "abc", connection: "keep-alive" },
        }),
      )

      const seen = python.received[0]
      assert.strictEqual(seen?.method, "POST")
      assert.deepStrictEqual(JSON.parse(seen?.body ?? ""), { question: "start Tatum?" })
      assert.strictEqual(seen?.headers.get("content-type"), "application/json")
      assert.strictEqual(seen?.headers.get("x-trace"), "abc")
      assert.isNull(seen?.headers.get("connection") ?? null)
    }))

  it.effect("answers with the Python app's status, headers and body, its failures included", () =>
    Effect.gen(function* () {
      const body = JSON.stringify({ detail: "No league 7.", code: "not_found", remedy: null })
      const python = upstream(
        ok(body, { status: 404, headers: { "content-type": "application/json", "x-request-id": "r1" } }),
      )
      const response = yield* send(python.fetch, new Request("http://gateway.test/api/leagues/7"))

      assert.strictEqual(response.status, 404)
      assert.strictEqual(response.headers.get("content-type"), "application/json")
      assert.strictEqual(response.headers.get("x-request-id"), "r1")
      assert.strictEqual(yield* text(response), body)
    }))

  it.effect("drops an encoding fetch has already undone", () =>
    Effect.gen(function* () {
      const python = upstream(ok("plain", { headers: { "content-encoding": "gzip", "content-length": "5" } }))
      const response = yield* send(python.fetch, new Request("http://gateway.test/api/players"))

      assert.isNull(response.headers.get("content-encoding"))
      assert.strictEqual(yield* text(response), "plain")
    }))

  it.effect("hands a redirect back to the browser rather than following it", () =>
    Effect.gen(function* () {
      const python = upstream(ok("", { status: 307, headers: { location: "/api/elsewhere" } }))
      const response = yield* send(python.fetch, new Request("http://gateway.test/api/platforms/yahoo/login"))

      assert.strictEqual(python.received[0]?.redirect, "manual")
      assert.strictEqual(response.status, 307)
      assert.strictEqual(response.headers.get("location"), "/api/elsewhere")
    }))

  it.effect("tells the client the Python app is down in the same body every failure has", () =>
    Effect.gen(function* () {
      const response = yield* send(refused, new Request("http://gateway.test/api/competitions"))
      const body = yield* errorBody(response)

      assert.strictEqual(response.status, 503)
      assert.strictEqual(body.code, "platform_unavailable")
      assert.strictEqual(body.remedy?.action, "retry")
    }))

  it.effect("refuses a method no route could answer, without asking the Python app", () =>
    Effect.gen(function* () {
      const python = upstream(ok("unexpected"))
      const response = yield* send(python.fetch, new Request("http://gateway.test/api/x", { method: "PROPFIND" }))
      const body = yield* errorBody(response)

      assert.strictEqual(response.status, 405)
      assert.strictEqual(body.code, "not_found")
      assert.strictEqual(python.received.length, 0)
    }))

  it("reads the path and query from an absolute URL or a bare path alike", () => {
    assert.strictEqual(pathAndQuery("http://host:1/api/a?b=1"), "/api/a?b=1")
    assert.strictEqual(pathAndQuery("/api/a?b=1"), "/api/a?b=1")
  })
})
