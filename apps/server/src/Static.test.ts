import { NodeFileSystem, NodePath } from "@effect/platform-node-shared"
import { assert, describe, it } from "@effect/vitest"
import { Effect, Layer } from "effect"
import { Etag, HttpPlatform } from "effect/http"
import { fileURLToPath } from "node:url"
import { network, refused, send } from "./support/Gateway"

/** A built UI: `index.html` and one asset, with a file beside it that must never be served. */
const DIST = fileURLToPath(new URL("./fixtures/web-dist/", import.meta.url))

const files = Layer.mergeAll(HttpPlatform.layer, Etag.layer).pipe(
  Layer.provideMerge(Layer.mergeAll(NodeFileSystem.layer, NodePath.layer)),
)

const get = (path: string, dist = DIST) =>
  send(refused, new Request(`http://gateway.test${path}`), { env: { FO_WEB_DIST: dist }, services: files })

const text = (response: Response) => Effect.promise(() => response.text())

describe("the built UI", () => {
  it.effect("serves a file of the build as it is", () =>
    Effect.gen(function* () {
      const response = yield* get("/assets/app.js")

      assert.strictEqual(response.status, 200)
      assert.strictEqual(yield* text(response), "export const app = 1\n")
    }),
  )

  it.effect("answers any other page with index.html, the client owning routing", () =>
    Effect.gen(function* () {
      const response = yield* get("/nba-yahoo/478.l.1/week")

      assert.strictEqual(response.status, 200)
      assert.include(yield* text(response), "<title>The Front Office</title>")
    }),
  )

  it.effect("never climbs out of the build, however the path is encoded", () =>
    Effect.gen(function* () {
      for (const path of ["/..%2Fsecret.env", "/assets/..%2F..%2Fsecret.env", "/%2e%2e/secret.env"]) {
        const body = yield* text(yield* get(path))

        assert.notInclude(body, "never-served", path)
      }
    }),
  )

  it.effect("leaves an /api path to the API: an unknown one reaches the Python app, never index.html", () =>
    Effect.gen(function* () {
      const python = network(() =>
        Response.json({ detail: "No route.", code: "not_found", remedy: null }, { status: 404 }),
      )
      const response = yield* send(python.fetch, new Request("http://gateway.test/api/nothing"), {
        env: { FO_WEB_DIST: DIST },
        services: files,
      })

      assert.strictEqual(response.status, 404)
      assert.strictEqual(python.received.length, 1)
    }),
  )

  it.effect("serves the API alone where the UI is not built", () =>
    Effect.gen(function* () {
      const response = yield* get("/nba-yahoo", fileURLToPath(new URL("./fixtures/no-build/", import.meta.url)))

      assert.strictEqual(response.status, 404)
    }),
  )
})
