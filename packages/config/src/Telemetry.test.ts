import { assert, describe, it } from "@effect/vitest"
import { ConfigProvider, Effect, Layer, Redacted } from "effect"
import { FetchHttpClient } from "effect/http"
import * as Telemetry from "./Telemetry"

/** Telemetry configured from `env`, exporting through a network that records what reached it. */
const configured = (env: Record<string, string>) => {
  const sent: Array<{ readonly url: string; readonly authorization: string | null }> = []
  const fetch = async (input: string | URL | Request, init?: RequestInit) => {
    const request = new Request(input, init)
    sent.push({ url: request.url, authorization: request.headers.get("authorization") })
    return new Response("{}", { status: 200 })
  }
  const layer = Telemetry.layer("front-office-test").pipe(
    Layer.provide(FetchHttpClient.layer),
    Layer.provide(Layer.succeed(FetchHttpClient.Fetch, fetch)),
    Layer.provide(ConfigProvider.layer(ConfigProvider.fromEnv({ env }))),
  )
  return { sent, layer }
}

/** A placeholder in the shape of a Logfire token, plainly fake. */
const FAKE_LOGFIRE_TOKEN = `pylf_v1_eu_${"x".repeat(8)}`

const traced = Effect.fn("Telemetry.test")(function* () {
  yield* Effect.logInfo("traced")
})

describe("Telemetry", () => {
  it.live("sends nothing and captures no prompt without a token", () =>
    Effect.gen(function* () {
      const { sent, layer } = configured({ LOGFIRE_CAPTURE_PROMPTS: "true", LOGFIRE_TOKEN: "" })
      const capture = yield* Effect.scoped(Effect.andThen(traced(), Telemetry.CapturePrompts).pipe(Effect.provide(layer)))

      assert.isTrue(capture)
      assert.deepStrictEqual(sent, [])
    }))

  it.live("exports spans to the token's Logfire region, authorised by the token", () =>
    Effect.gen(function* () {
      const token = FAKE_LOGFIRE_TOKEN
      const { sent, layer } = configured({ LOGFIRE_TOKEN: token })
      const capture = yield* Effect.scoped(Effect.andThen(traced(), Telemetry.CapturePrompts).pipe(Effect.provide(layer)))

      assert.isFalse(capture)
      assert.isTrue(sent.some(({ url }) => url === "https://logfire-eu.pydantic.dev/v1/traces"))
      assert.isTrue(sent.every(({ authorization }) => authorization === token))
    }))

  it.effect("finds Logfire in the US for a token that names no region", () =>
    Effect.sync(() => {
      assert.strictEqual(Telemetry.endpoint(Redacted.make("x".repeat(8))), "https://logfire-us.pydantic.dev")
    }))
})
