import { assert, describe, it } from "@effect/vitest"
import { Duration, Effect, Layer, Schema, Stream } from "effect"
import { AiError, LanguageModel, type Response } from "effect/ai"
import { TestClock } from "effect/testing"
import * as Routed from "./Routed"

/** What a fake provider was asked: each call's messages, as role and text. */
type Asked = Array<ReadonlyArray<readonly [string, string]>>

const textOf = (content: unknown): string =>
  typeof content === "string" ? content : (content as ReadonlyArray<{ readonly text?: string }>).map((part) => part.text ?? "").join("")

/** A provider answering each call from `answers` in turn: a text, or a failure of its own. */
const fake = (answers: ReadonlyArray<string | AiError.AiErrorReason>, asked: Asked = []) => {
  let call = 0
  return Layer.effect(
    LanguageModel.LanguageModel,
    LanguageModel.make({
      generateText: (options) => {
        asked.push(options.prompt.content.map((message) => [message.role, textOf(message.content)] as const))
        const answer = answers[Math.min(call++, answers.length - 1)]!
        if (typeof answer !== "string") return Effect.fail(AiError.make({ module: "Fake", method: "generateText", reason: answer }))
        const parts: Array<Response.PartEncoded> = [{ type: "text", text: answer }]
        return Effect.succeed(parts)
      },
      streamText: () => Stream.empty,
    }),
  )
}

const vendor = (name: string, model: Layer.Layer<LanguageModel.LanguageModel>): Routed.Vendor => ({
  name,
  setting: `${name.toUpperCase()}_API_KEY`,
  strong: model,
  fast: model,
  searching: model,
})

const Answer = Schema.Struct({ pick: Schema.String })

const routed = (vendors: ReadonlyArray<Routed.Vendor>) =>
  Effect.map(Routed.cooldowns, (rests) => Routed.make(Effect.succeed(vendors), ["A_API_KEY", "B_API_KEY"], rests))

const quota = (seconds?: number) => new AiError.RateLimitError(seconds === undefined ? {} : { retryAfter: Duration.seconds(seconds) })

describe("several providers as one model", () => {
  it.effect("answers from the next provider when the first is out of quota, and rests the first until its quota returns", () =>
    Effect.gen(function* () {
      const first: Asked = []
      const second: Asked = []
      const model = yield* routed([vendor("A", fake([quota(30), '{"pick":"a"}'], first)), vendor("B", fake(['{"pick":"b"}'], second))])

      assert.deepStrictEqual(yield* model.generateStructured("Pick one.", Answer), { pick: "b" })
      assert.deepStrictEqual(yield* model.generateStructured("Pick one.", Answer), { pick: "b" })
      assert.strictEqual(first.length, 1, "a resting provider is tried after the rested ones")

      yield* TestClock.adjust(Duration.seconds(31))
      assert.deepStrictEqual(yield* model.generateStructured("Pick one.", Answer), { pick: "a" })
    }),
  )

  it.effect("says every provider is out of quota, naming them, when none can answer", () =>
    Effect.gen(function* () {
      const model = yield* routed([vendor("A", fake([quota()])), vendor("B", fake([quota()]))])
      const error = yield* Effect.flip(model.generateStructured("Pick one.", Answer))

      assert.strictEqual(error._tag, "AiQuotaError")
      assert.include(error.detail, "A, B")
    }),
  )

  it.effect("reports a rejected key over an unusable answer, since a key is what can be fixed", () =>
    Effect.gen(function* () {
      const model = yield* routed([
        vendor("A", fake([new AiError.InternalProviderError({ description: "down" })])),
        vendor("B", fake([new AiError.AuthenticationError({ kind: "InvalidKey" })])),
      ])
      const error = yield* Effect.flip(model.reply([], "Hello?"))

      assert.strictEqual(error._tag, "AiKeyInvalidError")
      assert.include(error.detail, "B_API_KEY")
    }),
  )

  it.effect("is unavailable, naming every key that would turn it on, with no provider configured", () =>
    Effect.gen(function* () {
      const model = yield* routed([])
      const error = yield* Effect.flip(model.generateStructured("Pick one.", Answer))

      assert.isFalse(yield* model.available)
      assert.strictEqual(error._tag, "AiUnavailableError")
      assert.include(error.detail, "A_API_KEY or B_API_KEY")
    }),
  )
})

describe("an answer held to a schema", () => {
  it.effect("is read through the code fence a model adds", () =>
    Effect.gen(function* () {
      const model = yield* routed([vendor("A", fake(['```json\n{"pick":"a"}\n```']))])

      assert.deepStrictEqual(yield* model.generateStructured("Pick one.", Answer), { pick: "a" })
    }),
  )

  it.effect("is asked to repair itself once, with the answer and what was wrong with it", () =>
    Effect.gen(function* () {
      const asked: Asked = []
      const model = yield* routed([vendor("A", fake(['{"choice":"a"}', '{"pick":"a"}'], asked))])

      assert.deepStrictEqual(yield* model.generateStructured("Pick one.", Answer), { pick: "a" })
      const repair = asked[1]!
      assert.deepStrictEqual(repair.slice(0, 2), [
        ["user", "Pick one."],
        ["assistant", '{"choice":"a"}'],
      ])
      assert.include(repair[2]![1], "pick")
    }),
  )

  it.effect("fails as an unusable answer when the repair does not fit either", () =>
    Effect.gen(function* () {
      const model = yield* routed([vendor("A", fake(['{"choice":"a"}']))])
      const error = yield* Effect.flip(model.generateStructured("Pick one.", Answer))

      assert.strictEqual(error._tag, "AiFailedError")
    }),
  )

  it.effect("is described in an instruction where the model refuses a schema in the request", () =>
    Effect.gen(function* () {
      const asked: Asked = []
      const model = yield* routed([vendor("A", fake([new AiError.InvalidRequestError({}), '{"pick":"a"}'], asked))])

      assert.deepStrictEqual(yield* model.structureText("a", Answer, "Put it in the form."), { pick: "a" })
      const [system, user] = asked[1]!
      assert.strictEqual(system![0], "system")
      assert.include(system![1], "JSON Schema")
      assert.deepStrictEqual(user, ["user", "Put it in the form.\n\na"])
    }),
  )
})

describe("a conversation's turn", () => {
  it.effect("resends the history before the question, the model's turns as the assistant's", () =>
    Effect.gen(function* () {
      const asked: Asked = []
      const model = yield* routed([vendor("A", fake(["Fine."], asked))])
      const reply = yield* model.reply(
        [
          { role: "user", text: "Hi" },
          { role: "model", text: "Hello" },
        ],
        "How is my week?",
      )

      assert.strictEqual(reply, "Fine.")
      assert.deepStrictEqual(asked[0], [
        ["user", "Hi"],
        ["assistant", "Hello"],
        ["user", "How is my week?"],
      ])
    }),
  )

  it.effect("is a failed answer when the model says nothing", () =>
    Effect.gen(function* () {
      const model = yield* routed([vendor("A", fake(["  "]))])

      assert.strictEqual((yield* Effect.flip(model.reply([], "Hello?")))._tag, "AiFailedError")
    }),
  )
})
