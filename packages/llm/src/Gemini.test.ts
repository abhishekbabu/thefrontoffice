import { assert, describe, it } from "@effect/vitest"
import { Duration, Schema } from "effect"
import { Prompt } from "effect/ai"
import * as Gemini from "./Gemini"

const Answer = Schema.Struct({ pick: Schema.String })

const conversation = Prompt.make([
  { role: "system", content: "Be brief." },
  { role: "user", content: "Hi" },
  { role: "assistant", content: "Hello" },
  { role: "user", content: "Pick one." },
])

describe("a request to Gemini", () => {
  it("carries the conversation as turns, the system turns as its instruction, and the schema it is held to", () => {
    const body = Gemini.body(conversation, { type: "json", objectName: "Answer", schema: Answer }, false)

    assert.deepStrictEqual(
      body.contents.map((content) => [content.role, content.parts[0]?.text]),
      [
        ["user", "Hi"],
        ["model", "Hello"],
        ["user", "Pick one."],
      ],
    )
    assert.deepStrictEqual(body.systemInstruction, { parts: [{ text: "Be brief." }] })
    assert.strictEqual(body.generationConfig?.responseMimeType, "application/json")
    assert.include(JSON.stringify(body.generationConfig?.responseJsonSchema), "pick")
    assert.isUndefined(body.tools)
  })

  it("searches the web in prose: Gemini cannot hold a searched answer to a schema", () => {
    const body = Gemini.body(conversation, { type: "json", objectName: "Answer", schema: Answer }, true)

    assert.deepStrictEqual(body.tools, [{ google_search: {} }])
    assert.isUndefined(body.generationConfig)
  })
})

describe("a refusal from Gemini", () => {
  it("is a rejected key where Google says the key is not valid, whatever its status", () => {
    assert.strictEqual(Gemini.refusal(400, { error: { message: "API key not valid. Please pass a valid API key." } })._tag, "AuthenticationError")
    assert.strictEqual(Gemini.refusal(403, {})._tag, "AuthenticationError")
  })

  it("is a spent quota with Google's own wait, where it gives one", () => {
    const reason = Gemini.refusal(429, { error: { status: "RESOURCE_EXHAUSTED", details: [{}, { retryDelay: "34s" }] } })

    assert.strictEqual(reason._tag, "RateLimitError")
    assert.deepStrictEqual(reason._tag === "RateLimitError" ? reason.retryAfter : undefined, Duration.seconds(34))
  })

  it("is anything else by its status", () => {
    assert.strictEqual(Gemini.refusal(500, "not json")._tag, "InternalProviderError")
  })
})
