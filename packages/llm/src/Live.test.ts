import { assert, describe, it } from "@effect/vitest"
import { Effect, Layer, Redacted, Schema } from "effect"
import { FetchHttpClient } from "effect/http"
import * as Routed from "./Routed"
import * as Vendors from "./Vendors"

/**
 * One live call to each provider, held to a schema and then as a conversation:
 * integration tests, skipped unless `FO_INTEGRATION=1`, each provider only
 * where its key is in the environment. They ask nothing about anyone: a
 * colour, then a word.
 */

const live = process.env["FO_INTEGRATION"] === "1"
const key = (name: string) => {
  const value = process.env[name]
  return value === undefined || value === "" ? undefined : Redacted.make(value)
}

const http = FetchHttpClient.layer
const Colour = Schema.Struct({ colour: Schema.String, primary: Schema.Boolean })

const providers: ReadonlyArray<readonly [string, () => Routed.Vendor | undefined]> = [
  ["Gemini", () => (key("GOOGLE_API_KEY") ? Vendors.gemini(key("GOOGLE_API_KEY")!, http) : undefined)],
  [
    "Groq",
    () => (key("GROQ_API_KEY") ? Vendors.groq(key("GROQ_API_KEY")!, process.env["GROQ_ANALYSIS_MODEL"] ?? "openai/gpt-oss-120b", process.env["GROQ_PARSING_MODEL"] ?? "openai/gpt-oss-20b", http) : undefined),
  ],
  [
    "OpenRouter",
    () =>
      key("OPENROUTER_API_KEY")
        ? Vendors.openrouter(
            key("OPENROUTER_API_KEY")!,
            process.env["OPENROUTER_ANALYSIS_MODEL"] ?? "nvidia/nemotron-3.5-super-vl:free",
            process.env["OPENROUTER_PARSING_MODEL"] ?? "nvidia/nemotron-3.5-super-vl:free",
            http,
          )
        : undefined,
  ],
]

describe.skipIf(!live)("each provider, live", () => {
  for (const [name, build] of providers) {
    const vendor = build()
    it.live.skipIf(vendor === undefined)(`${name} answers to a schema and in a conversation`, () =>
      Effect.gen(function* () {
        const model = Routed.make(Effect.succeed([vendor!]), Vendors.SETTINGS, yield* Routed.cooldowns)
        const structured = yield* model.generateStructured("Name one primary colour of light, and say whether it is primary.", Colour)
        const reply = yield* model.reply([{ role: "user", text: "Remember the word 'kestrel'." }, { role: "model", text: "Noted." }], "Which word did I ask you to remember? One word.")

        assert.isTrue(structured.primary)
        assert.include(reply.toLowerCase(), "kestrel")
      }).pipe(Effect.provide(Layer.empty)),
    120_000)
  }
})
