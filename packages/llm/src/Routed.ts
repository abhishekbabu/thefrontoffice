import {
  AiFailedError,
  type AiFailure,
  AiKeyInvalidError,
  AiQuotaError,
  AiUnavailableError,
  type AnalysisModel,
  type HistoryTurn,
} from "@fo/domain"
import { Clock, Duration, Effect, ExecutionPlan, Layer, Ref, Schema } from "effect"
import { type AiError, LanguageModel, Model, type Prompt } from "effect/ai"

/**
 * Several providers behind one `AnalysisModel`, failing over between them
 * (`llm/routing.py`). Free tiers run out, by the minute on Groq and by the day
 * on Gemini, so every call goes to the first provider configured and not
 * resting, as an `ExecutionPlan` step each, and moves on when that one cannot
 * answer: a spent quota rests the provider for as long as it asked (a minute
 * where it did not say); a rejected key or an unusable answer moves on
 * without resting it, so a key fixed in Settings is tried on the next call.
 */

/** One provider: its strong model, which analyses, its fast one, which parses, and one that may search, for chat. */
export interface Vendor {
  /** As a person would say it: 'Gemini', 'Groq'. */
  readonly name: string
  /** The environment variable holding its key, which an error points at. */
  readonly setting: string
  readonly strong: Layer.Layer<LanguageModel.LanguageModel>
  readonly fast: Layer.Layer<LanguageModel.LanguageModel>
  /** The strong model with web search, where the provider has it; else the strong model. */
  readonly searching: Layer.Layer<LanguageModel.LanguageModel>
}

/** Where a provider gives no Retry-After: Groq's limits are per minute. */
export const DEFAULT_COOLDOWN = Duration.minutes(1)

/**
 * When each provider may be tried again, by name, in epoch milliseconds. One
 * outlives the requests that use it: a cooldown that forgot itself between
 * requests would send every report straight back into the same spent quota.
 */
export type Cooldowns = Ref.Ref<ReadonlyMap<string, number>>

export const cooldowns: Effect.Effect<Cooldowns> = Ref.make<ReadonlyMap<string, number>>(new Map())

export const SCHEMA_INSTRUCTION = (schema: string) =>
  "Answer with a single JSON object and nothing else — no prose, no code fence. " +
  `It must validate against this JSON Schema:\n${schema}`

export const REPAIR_INSTRUCTION = (errors: string) =>
  `That answer did not validate against the schema:\n${errors}\n\n` +
  "Return the corrected JSON object only, changing nothing the errors do not require."

const NO_FIT = "The model's answer did not fit the expected shape. Try again."

const FENCE = /^\s*```(?:json)?\s*|\s*```\s*$/g

/** The JSON inside a ```json fence, which models add however they are asked. */
export const unfenced = (text: string): string => text.trim().replace(FENCE, "")

interface Failed {
  readonly vendor: string
  readonly error: AiFailure
  readonly retryAfter: Duration.Duration | undefined
}

/** A vendor's failure as one of the three things worth telling apart: a key to fix, a quota to wait out, or no answer. */
export const translate = (error: AiError.AiError, vendor: Pick<Vendor, "name" | "setting">): Failed => {
  const reason = error.reason
  if (reason._tag === "AuthenticationError") {
    return { vendor: vendor.name, error: new AiKeyInvalidError({ detail: `${vendor.name} rejected the API key in ${vendor.setting}.` }), retryAfter: undefined }
  }
  const tooLarge = reason._tag === "InvalidRequestError" && reason.http?.response?.status === 413
  if (reason._tag === "RateLimitError" || reason._tag === "QuotaExhaustedError" || tooLarge) {
    return {
      vendor: vendor.name,
      error: new AiQuotaError({ detail: `${vendor.name} API quota exhausted. Try again once it resets.` }),
      retryAfter: error.retryAfter,
    }
  }
  return { vendor: vendor.name, error: new AiFailedError({ detail: reason._tag === "StructuredOutputError" ? NO_FIT : "The model returned no usable answer. Try again." }), retryAfter: undefined }
}

const PRIORITY: ReadonlyArray<AiFailure["_tag"]> = ["AiKeyInvalidError", "AiQuotaError", "AiFailedError"]

/** One error for a call every provider failed: the most actionable, since a key is something to go and fix and a quota only waits. */
export const verdict = (failures: ReadonlyArray<Failed>): AiFailure => {
  const quotas = failures.filter((failed) => failed.error._tag === "AiQuotaError")
  if (quotas.length === failures.length && quotas.length > 1) {
    const names = quotas.map((failed) => failed.vendor).join(", ")
    return new AiQuotaError({ detail: `Every configured model is out of quota (${names}). Analysis will work again once one resets.` })
  }
  const rank = (failed: Failed) => PRIORITY.indexOf(failed.error._tag)
  return failures.reduce((best, failed) => (rank(failed) < rank(best) ? failed : best)).error
}

/** The keys any one of which would turn analysis on, as `AIUnavailableError` names them. */
export const unavailable = (settings: ReadonlyArray<string>): AiUnavailableError => {
  const last = settings.at(-1)
  const rest = settings.slice(0, -1)
  const named = rest.length > 0 ? ` — ${rest.join(", ")} or ${last}` : last !== undefined && last !== "" ? ` — ${last}` : ""
  return new AiUnavailableError({ detail: `No model key set${named}.` })
}

/** The model held to `schema`, its answer read through any code fence and repaired once where it does not fit. */
const structured = <A, I extends Readonly<Record<string, unknown>>>(prompt: string, schema: Schema.Codec<A, I>) =>
  Effect.gen(function* () {
    const model = yield* LanguageModel.LanguageModel
    const decode = (text: string) => Schema.decodeUnknownEffect(Schema.fromJsonString(schema))(unfenced(text))
    const user: Prompt.MessageEncoded = { role: "user", content: prompt }
    /** The answer, decoded, or the text that would not decode and why. */
    const ask = (messages: ReadonlyArray<Prompt.MessageEncoded>, described: boolean) =>
      (described
        ? Effect.map(model.generateText({ prompt: messages }), (response) => response.text)
        : model.generateObject({ prompt: messages, schema }).pipe(
            Effect.map((response) => JSON.stringify(Schema.encodeSync(schema)(response.value))),
            Effect.catchReason("AiError", "StructuredOutputError", (reason) => Effect.succeed(reason.responseText)),
          )
      ).pipe(
        Effect.flatMap((text) =>
          decode(text).pipe(
            Effect.map((value) => ({ value, text, errors: "" })),
            Effect.catch((error) => Effect.succeed({ value: undefined, text, errors: error.message })),
          ),
        ),
      )
    // Where the model refuses a schema in the request, it is described in an instruction instead.
    const [messages, described, first] = yield* ask([user], false).pipe(
      Effect.map((found) => [[user], false, found] as const),
      Effect.catchReason("AiError", "InvalidRequestError", () =>
        Effect.gen(function* () {
          const system: Prompt.MessageEncoded = { role: "system", content: SCHEMA_INSTRUCTION(JSON.stringify(Schema.toJsonSchemaDocument(schema).schema)) }
          yield* Effect.logInfo("The model does not enforce a schema; describing it instead")
          return [[system, user], true, yield* ask([system, user], true)] as const
        }),
      ),
    )
    if (first.value !== undefined) return first.value
    yield* Effect.logWarning(`The answer failed its schema; asking once to repair it`)
    const repaired = yield* ask(
      [...messages, { role: "assistant", content: first.text }, { role: "user", content: REPAIR_INSTRUCTION(first.errors) }],
      described,
    )
    if (repaired.value !== undefined) return repaired.value
    return yield* new AiFailedError({ detail: NO_FIT })
  })

/** The model's next turn after `history`, never empty. */
const replying = (history: ReadonlyArray<HistoryTurn>, message: string) =>
  Effect.gen(function* () {
    const model = yield* LanguageModel.LanguageModel
    const prompt: Array<Prompt.MessageEncoded> = [
      ...history.map((turn): Prompt.MessageEncoded => (turn.role === "user" ? { role: "user", content: turn.text } : { role: "assistant", content: turn.text })),
      { role: "user", content: message },
    ]
    const response = yield* model.generateText({ prompt })
    if (response.text.trim() === "") return yield* new AiFailedError({ detail: "The model returned an empty answer." })
    return response.text
  })

/**
 * The `AnalysisModel` over `vendors`, read per call so a key saved while the
 * server runs is used on the next one, in preference order.
 */
export const make = (vendors: Effect.Effect<ReadonlyArray<Vendor>>, settings: ReadonlyArray<string>, rests: Cooldowns): AnalysisModel["Service"] => {
  /** Rested providers first, in preference order; then the resting ones, since a cooldown is only a guess. */
  const ordered = Effect.gen(function* () {
    const found = yield* vendors
    const now = yield* Clock.currentTimeMillis
    const until = yield* Ref.get(rests)
    const resting = (vendor: Vendor) => (until.get(vendor.name) ?? 0) > now
    return [...found.filter((v) => !resting(v)), ...found.filter(resting)]
  })

  /** `call` with each provider's model for `job` in turn, until one answers. */
  const attempt = <A>(job: (vendor: Vendor) => Layer.Layer<LanguageModel.LanguageModel>, call: Effect.Effect<A, AiError.AiError | AiFailure, LanguageModel.LanguageModel>) =>
    Effect.gen(function* () {
      const [first, ...rest] = yield* ordered
      if (first === undefined) return yield* unavailable(settings)
      const byName = new Map([first, ...rest].map((vendor) => [vendor.name, vendor] as const))
      const failures = yield* Ref.make<ReadonlyArray<Failed>>([])
      const step = (vendor: Vendor) => ({ provide: Layer.merge(job(vendor), Layer.succeed(Model.ProviderName, vendor.name)), attempts: 1 })
      const plan = ExecutionPlan.make(step(first), ...rest.map(step))
      const once = Effect.gen(function* () {
        const vendor = byName.get(yield* Model.ProviderName)!
        return yield* call.pipe(
          Effect.catch((error) => {
            const failed = error._tag === "AiError" ? translate(error, vendor) : { vendor: vendor.name, error, retryAfter: undefined }
            return Effect.gen(function* () {
              yield* Ref.update(failures, (all) => [...all, failed])
              if (failed.error._tag === "AiQuotaError") {
                const now = yield* Clock.currentTimeMillis
                const wait = Duration.toMillis(failed.retryAfter ?? DEFAULT_COOLDOWN)
                yield* Ref.update(rests, (until) => new Map([...until, [vendor.name, now + wait]]))
                yield* Effect.logWarning(`${vendor.name} is out of quota; resting it and trying the next provider`)
              } else {
                yield* Effect.logWarning(`${vendor.name} could not answer (${failed.error._tag}); trying the next provider`)
              }
              return yield* Effect.fail(failed.error)
            })
          }),
        )
      })
      return yield* once.pipe(
        Effect.withExecutionPlan(plan),
        Effect.catch(() => Effect.flatMap(Ref.get(failures), (all) => Effect.fail(verdict(all)))),
      )
    })

  return {
    available: Effect.map(vendors, (found) => found.length > 0),
    generateStructured: (prompt, schema) => attempt((v) => v.strong, structured(prompt, schema)),
    structureText: (text, schema, instruction) =>
      attempt((v) => v.fast, structured(`${instruction}\n\n${text}`, schema)),
    reply: (history, message, search = false) => attempt((v) => (search ? v.searching : v.strong), replying(history, message)),
  }
}
