import { OpenAiClient, OpenAiLanguageModel } from "@effect/ai-openai-compat"
import { OpenRouterClient, OpenRouterLanguageModel } from "@effect/ai-openrouter"
import { Layer, type Redacted } from "effect"
import type { HttpClient } from "effect/http"
import * as Gemini from "./Gemini"
import type { Vendor } from "./Routed"

/**
 * The providers this app can use, each from its key and its two models
 * (`openai_compatible/providers.py`): Gemini over its own REST API, Groq
 * through the OpenAI-compatible chat API, OpenRouter through its own package.
 * A provider without a key is left out; their order is the order preferred.
 */

export const GROQ_URL = "https://api.groq.com/openai/v1"

/** What the vendors are built from: each provider's key, where set, and Groq's and OpenRouter's two models. */
export interface Keys {
  readonly gemini: Redacted.Redacted<string> | undefined
  readonly groq: Redacted.Redacted<string> | undefined
  readonly groqAnalysisModel: string
  readonly groqParsingModel: string
  readonly openrouter: Redacted.Redacted<string> | undefined
  readonly openrouterAnalysisModel: string
  readonly openrouterParsingModel: string
}

/** Every key's setting, in the order preferred: what `AiUnavailableError` names. */
export const SETTINGS = [Gemini.KEY_SETTING, "GROQ_API_KEY", "OPENROUTER_API_KEY"] as const

/** Requests a schema the model need not hold every field of strictly, as the Python adapter asked (`strict: False`). */
const LOOSE = { strictJsonSchema: false } as const

export const gemini = (apiKey: Redacted.Redacted<string>, http: Layer.Layer<HttpClient.HttpClient>): Vendor => ({
  name: Gemini.NAME,
  setting: Gemini.KEY_SETTING,
  strong: Gemini.layer({ apiKey, model: Gemini.MODEL_PRO }).pipe(Layer.provide(http)),
  fast: Gemini.layer({ apiKey, model: Gemini.MODEL_FLASH }).pipe(Layer.provide(http)),
  searching: Gemini.layer({ apiKey, model: Gemini.MODEL_PRO, search: true }).pipe(Layer.provide(http)),
})

export const groq = (apiKey: Redacted.Redacted<string>, analysis: string, parsing: string, http: Layer.Layer<HttpClient.HttpClient>): Vendor => {
  const client = OpenAiClient.layer({ apiKey, apiUrl: GROQ_URL }).pipe(Layer.provide(http))
  const strong = OpenAiLanguageModel.layer({ model: analysis, config: LOOSE }).pipe(Layer.provide(client))
  // No web search on Groq: the prompts carry the news themselves, which is what search was asked for.
  return { name: "Groq", setting: "GROQ_API_KEY", strong, fast: OpenAiLanguageModel.layer({ model: parsing, config: LOOSE }).pipe(Layer.provide(client)), searching: strong }
}

export const openrouter = (apiKey: Redacted.Redacted<string>, analysis: string, parsing: string, http: Layer.Layer<HttpClient.HttpClient>): Vendor => {
  const client = OpenRouterClient.layer({ apiKey }).pipe(Layer.provide(http))
  const strong = OpenRouterLanguageModel.layer({ model: analysis, config: LOOSE }).pipe(Layer.provide(client))
  return { name: "OpenRouter", setting: "OPENROUTER_API_KEY", strong, fast: OpenRouterLanguageModel.layer({ model: parsing, config: LOOSE }).pipe(Layer.provide(client)), searching: strong }
}

/** Every provider with a key, in the order preferred: Gemini, then Groq, then OpenRouter. */
export const vendors = (keys: Keys, http: Layer.Layer<HttpClient.HttpClient>): ReadonlyArray<Vendor> => [
  ...(keys.gemini !== undefined ? [gemini(keys.gemini, http)] : []),
  ...(keys.groq !== undefined ? [groq(keys.groq, keys.groqAnalysisModel, keys.groqParsingModel, http)] : []),
  ...(keys.openrouter !== undefined ? [openrouter(keys.openrouter, keys.openrouterAnalysisModel, keys.openrouterParsingModel, http)] : []),
]
