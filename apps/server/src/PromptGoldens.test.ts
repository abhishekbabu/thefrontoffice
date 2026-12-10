import { Golden } from "@fo/api"
import { DiskCache } from "@fo/platforms"
import { AnswerCache } from "@fo/storage"
import { assert, describe, it } from "@effect/vitest"
import { DateTime, Effect, Layer, Option, Schema } from "effect"
import { readFileSync } from "node:fs"
import { recordedAt } from "./support/Fpl"
import { network, type Received, serving } from "./support/Gateway"

/**
 * What the Python app told the model about the FPL week fixture, recorded by
 * `scripts/record_prompt_goldens.py` with a stand-in model: the week judged and
 * read back, then a conversation asked about pages, an item and a player. This
 * server is asked the same over the same fixture at the same instant, with
 * Gemini played by a fake answering as that stand-in did, and must send the
 * model the same text, character for character, and answer the same.
 *
 * A migration oracle, deleted with the Python app: it holds the prompts as
 * written, which a permanent test should not.
 */

const Sent = Schema.Struct({ kind: Schema.Literals(["structured", "reply"]), text: Schema.String, history: Schema.optionalKey(Schema.Number) })
type Sent = typeof Sent.Type

const Recorded = Schema.Struct({
  recorded_at: Schema.String,
  answer: Schema.Unknown,
  cases: Schema.Array(Schema.Struct({ name: Schema.String, request: Schema.Unknown, status: Schema.Number, body: Schema.Unknown, sent: Schema.Array(Sent) })),
})

const recorded = Schema.decodeUnknownSync(Recorded)(
  JSON.parse(readFileSync(new URL("fixtures/fpl/week/prompts.json", import.meta.url), "utf8")),
)

/** The answers cache in memory, every write kept: the store this server owns for FPL's judgments. */
const answers = () => {
  const kept = new Map<string, DiskCache.Hit>()
  return Layer.succeed(AnswerCache, {
    ...DiskCache.empty("answers"),
    lookup: (key) => Effect.succeed(Option.fromNullishOr(kept.get(key))),
    set: (key, value, at) =>
      Effect.map(DateTime.now, (now) => void kept.set(key, { value: JSON.parse(JSON.stringify(value)), storedAt: at ?? now })),
  })
}

interface Content {
  readonly role: string
  readonly parts: ReadonlyArray<{ readonly text: string }>
}

/** Gemini, answering as the recorder's stand-in did: the canned judgment to a schema, 'Reply n.' in a conversation. FPL unreachable. */
const gemini = () => {
  const sent: Array<Sent> = []
  const answer = (received: Received) => {
    if (!received.url.startsWith("https://generativelanguage.googleapis.com/")) return new Response("", { status: 599 })
    const body = JSON.parse(received.body) as { contents: ReadonlyArray<Content>; generationConfig?: unknown }
    const last = body.contents.at(-1)?.parts.map((part) => part.text).join("") ?? ""
    let text: string
    if (body.generationConfig !== undefined) {
      sent.push({ kind: "structured", text: last })
      text = JSON.stringify(recorded.answer)
    } else {
      sent.push({ kind: "reply", history: body.contents.length - 1, text: last })
      text = `Reply ${sent.filter((each) => each.kind === "reply").length}.`
    }
    return Response.json({ candidates: [{ content: { parts: [{ text }] }, finishReason: "STOP" }], usageMetadata: {} })
  }
  return { sent, ...network(answer) }
}

const V2 = "http://gateway.test/api/competitions/premier-league/platforms/fpl/leagues/1"

const body = (response: Response) => Effect.promise((): Promise<unknown> => response.json())

const same = (ours: unknown, theirs: unknown, what: string) => {
  const parted = Golden.firstDifference(ours, theirs)
  assert.isTrue(
    Option.isNone(parted),
    Option.match(parted, { onNone: () => "", onSome: (d) => `${what} ${d.path}: ${JSON.stringify(d.left)} vs Python ${JSON.stringify(d.right)}` }),
  )
}

describe("the model told an FPL week as the Python app tells it", () => {
  it.effect("judges and converses, sending the model the same text and answering the same", () =>
    Effect.scoped(
      Effect.gen(function* () {
        const { setup } = recordedAt("week")
        const model = gemini()
        const ask = yield* serving(model.fetch, { ...setup, answers: answers(), env: { ...setup.env, GOOGLE_API_KEY: "test-key" } })
        const cases = new Map(recorded.cases.map((each) => [each.name, each]))
        const at = (name: string) => cases.get(name)!

        /** Send `request`, then hold it to the case `name`: its status, and every text the model was sent. */
        const check = (name: string, request: Request) =>
          Effect.gen(function* () {
            const before = model.sent.length
            const response = yield* ask(request)
            const expected = at(name)
            // v2 answers a conversation opened with 201 Created, where v1 said 200.
            assert.strictEqual(response.status, name === "chat.open" ? 201 : expected.status, name)
            const sent = model.sent.slice(before)
            assert.strictEqual(sent.length, expected.sent.length, `${name}: how many calls`)
            sent.forEach((each, i) => {
              const theirs = expected.sent[i]!
              assert.strictEqual(each.kind, theirs.kind, name)
              assert.strictEqual(each.history, theirs.history, `${name}: the history resent`)
              assert.strictEqual(each.text, theirs.text, `${name}: the text sent`)
            })
            return yield* body(response)
          })

        same(yield* check("judgment.before", new Request(`${V2}/judgment`)), at("judgment.before").body, "judgment.before")
        // v2 answers a judgment with the judgment as kept; v1 with the report alone.
        const judged = yield* check("judgment.judge", new Request(`${V2}/judgment`, { method: "POST" }))
        same(judged, at("judgment.latest").body, "judgment.judge")
        same(yield* check("judgment.again", new Request(`${V2}/judgment`, { method: "POST" })), at("judgment.latest").body, "judgment.again")
        same(yield* check("judgment.latest", new Request(`${V2}/judgment`)), at("judgment.latest").body, "judgment.latest")

        const opened = (yield* check("chat.open", new Request(`${V2}/chats`, { method: "POST" }))) as { readonly chat_id: string }
        const turns = `http://gateway.test/api/chats/${opened.chat_id}/turns`
        const questions = recorded.cases.filter((each) => each.name.startsWith("chat.ask."))
        for (const question of questions) {
          const answered = yield* check(
            question.name,
            new Request(turns, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(question.request) }),
          )
          const theirs = question.body as { readonly code?: string }
          if (question.status === 200) same(answered, question.body, question.name)
          else assert.strictEqual((answered as { readonly code?: string }).code, theirs.code, question.name)
        }
        same(yield* check("chat.turns", new Request(turns)), at("chat.turns").body, "chat.turns")
      }),
    ),
  )
})
