import { Duration, Effect, Layer, Option, Predicate, Redacted, Schema, Stream } from "effect"
import { AiError, LanguageModel, type Prompt, type Response, Tool } from "effect/ai"
import { HttpClient, HttpClientRequest, type HttpClientResponse } from "effect/http"

/**
 * Gemini as an `effect/ai` `LanguageModel`, by hand over its REST API
 * (`llm/gemini/client.py`): `@effect/ai-google` has no release for Effect 4.
 * One `generateContent` call a turn: the conversation as `contents`, a JSON
 * answer held to `responseJsonSchema`, or Google Search as a tool. Gemini
 * cannot combine a response schema with Search, so a model built with search
 * answers in prose, and a caller wanting both structures it in a second pass.
 */

/** The two models: Pro analyses, Flash parses. Never a `-preview`. */
export const MODEL_PRO = "gemini-2.5-pro"
export const MODEL_FLASH = "gemini-2.5-flash"

export const NAME = "Gemini"
export const KEY_SETTING = "GOOGLE_API_KEY"

const API = "https://generativelanguage.googleapis.com/v1beta/models"

export interface Options {
  readonly apiKey: Redacted.Redacted<string>
  readonly model: string
  /** Whether the model may search the web; such a model answers in prose, never to a schema. */
  readonly search?: boolean
}

const Part = Schema.Struct({ text: Schema.optionalKey(Schema.String), thought: Schema.optionalKey(Schema.Boolean) })

/** What a `generateContent` answer carries that is read here. */
const Answer = Schema.Struct({
  candidates: Schema.optionalKey(
    Schema.Array(
      Schema.Struct({
        content: Schema.optionalKey(Schema.Struct({ parts: Schema.optionalKey(Schema.Array(Part)) })),
        finishReason: Schema.optionalKey(Schema.String),
      }),
    ),
  ),
  usageMetadata: Schema.optionalKey(
    Schema.Struct({
      promptTokenCount: Schema.optionalKey(Schema.Number),
      candidatesTokenCount: Schema.optionalKey(Schema.Number),
      totalTokenCount: Schema.optionalKey(Schema.Number),
      cachedContentTokenCount: Schema.optionalKey(Schema.Number),
    }),
  ),
})

/** A refusal's body: Google's RPC status, with a `RetryInfo` detail on a spent quota. */
const Refusal = Schema.Struct({
  error: Schema.optionalKey(
    Schema.Struct({
      message: Schema.optionalKey(Schema.String),
      status: Schema.optionalKey(Schema.String),
      details: Schema.optionalKey(Schema.Array(Schema.Struct({ retryDelay: Schema.optionalKey(Schema.String) }))),
    }),
  ),
})

const failure = (method: string, reason: AiError.AiErrorReason) => AiError.make({ module: "GeminiLanguageModel", method, reason })

/** `"34s"` or `"1.5s"`, as Google writes a delay. */
const seconds = (delay: string | undefined): Duration.Duration | undefined => {
  const match = delay === undefined ? null : /^(\d+(?:\.\d+)?)s$/.exec(delay)
  return match === null ? undefined : Duration.seconds(Number(match[1]))
}

/**
 * A refusal sorted into what is worth telling apart: a rejected key (some
 * arrive as a 400 that says so), a spent quota with how long to wait, or
 * anything else by its status.
 */
export const refusal = (status: number, body: unknown): AiError.AiErrorReason => {
  const decoded = Schema.decodeUnknownOption(Refusal)(body)
  const error = Option.isSome(decoded) ? decoded.value.error : undefined
  const message = error?.message ?? ""
  if (status === 401 || status === 403 || message.includes("API key not valid")) {
    return new AiError.AuthenticationError({ kind: "InvalidKey", description: message })
  }
  if (status === 429 || error?.status === "RESOURCE_EXHAUSTED") {
    const wait = seconds(error?.details?.find((detail) => detail.retryDelay !== undefined)?.retryDelay)
    return new AiError.RateLimitError(wait === undefined ? {} : { retryAfter: wait })
  }
  return AiError.reasonFromHttpStatus({ status, description: message })
}

/** The text of a user's or the model's turn. */
const textOf = (content: string | ReadonlyArray<{ readonly type: string }>): string =>
  typeof content === "string"
    ? content
    : content.flatMap((part) => (part.type === "text" && "text" in part && Predicate.isString(part.text) ? [part.text] : [])).join("")

/** The request body for `options`: the conversation, its system turns as the instruction, and the answer's form. */
export const body = (prompt: Prompt.Prompt, format: LanguageModel.ProviderOptions["responseFormat"], search: boolean) => {
  const system = prompt.content.flatMap((message) => (message.role === "system" ? [message.content] : []))
  const contents = prompt.content.flatMap((message) =>
    message.role === "user" || message.role === "assistant"
      ? [{ role: message.role === "user" ? "user" : "model", parts: [{ text: textOf(message.content) }] }]
      : [],
  )
  const json =
    format.type === "json" && !search
      ? { responseMimeType: "application/json", responseJsonSchema: Tool.getJsonSchemaFromSchema(format.schema) }
      : undefined
  return {
    contents,
    ...(system.length > 0 ? { systemInstruction: { parts: [{ text: system.join("\n\n") }] } } : {}),
    ...(json !== undefined ? { generationConfig: json } : {}),
    ...(search ? { tools: [{ google_search: {} }] } : {}),
  }
}

const usageOf = (answer: typeof Answer.Type) => ({
  inputTokens: {
    uncached: undefined,
    total: answer.usageMetadata?.promptTokenCount,
    cacheRead: answer.usageMetadata?.cachedContentTokenCount,
    cacheWrite: undefined,
  },
  outputTokens: { total: answer.usageMetadata?.candidatesTokenCount, text: undefined, reasoning: undefined },
})

const FINISH: Readonly<Record<string, Response.FinishReason>> = {
  STOP: "stop",
  MAX_TOKENS: "length",
  SAFETY: "content-filter",
  RECITATION: "content-filter",
}

/** A `LanguageModel` over one Gemini model. */
export const make = Effect.fnUntraced(function* (options: Options) {
  const http = yield* HttpClient.HttpClient
  const search = options.search ?? false
  const generate = Effect.fnUntraced(function* (provider: LanguageModel.ProviderOptions) {
    const request = HttpClientRequest.post(`${API}/${options.model}:generateContent`).pipe(
      HttpClientRequest.setHeader("x-goog-api-key", Redacted.value(options.apiKey)),
      HttpClientRequest.bodyJsonUnsafe(body(provider.prompt, provider.responseFormat, search)),
    )
    const response: HttpClientResponse.HttpClientResponse = yield* http.execute(request).pipe(
      Effect.mapError((error) => failure("generateText", new AiError.NetworkError({ reason: "TransportError", url: request.url, method: "POST", description: error.message }))),
    )
    const json = yield* response.json.pipe(Effect.orElseSucceed((): unknown => ({})))
    if (response.status >= 400) return yield* failure("generateText", refusal(response.status, json))
    const answer = yield* Schema.decodeUnknownEffect(Answer)(json).pipe(
      Effect.mapError((error) => failure("generateText", new AiError.InvalidResponseError({ description: error.message }))),
    )
    const candidate = answer.candidates?.[0]
    const text = (candidate?.content?.parts ?? [])
      .filter((part) => part.thought !== true)
      .map((part) => part.text ?? "")
      .join("")
    yield* Effect.logInfo(
      `${options.model} responded: ${answer.usageMetadata?.promptTokenCount ?? "?"} in, ${answer.usageMetadata?.candidatesTokenCount ?? "?"} out`,
    )
    const parts: Array<Response.PartEncoded> = [
      { type: "text", text },
      { type: "finish", reason: FINISH[candidate?.finishReason ?? ""] ?? "other", usage: usageOf(answer) },
    ]
    return parts
  })
  return yield* LanguageModel.make({
    generateText: generate,
    streamText: () => Stream.fail(failure("streamText", new AiError.InvalidUserInputError({ description: "Gemini is called whole here, never streamed." }))),
  })
})

/** The `LanguageModel` of one Gemini model, over the `HttpClient` provided. */
export const layer = (options: Options) => Layer.effect(LanguageModel.LanguageModel, make(options))
