import { AnalysisModel } from "@fo/domain"
import { Routed, Vendors } from "@fo/llm"
import { Config, Effect, Layer, Option, Redacted } from "effect"
import { HttpClient } from "effect/http"

/**
 * The model the engines here call: every provider with a key, in the order
 * preferred, failing over with a cooldown that outlives the request
 * (`bootstrap.default_model`). Keys are read on each call, so `KEY=`, which
 * `.env` writes for "I do not use this", reads as no key at all.
 */

const key = (name: string) =>
  Config.option(Config.String(name)).pipe(
    Effect.map(Option.filter((value) => value.trim() !== "")),
    Effect.map(Option.map(Redacted.make)),
    Effect.map(Option.getOrUndefined),
    Effect.orElseSucceed(() => undefined),
  )

const text = (name: string, fallback: string) =>
  Config.String(name).pipe(
    Config.withDefault(fallback),
    Effect.map((value) => (value.trim() === "" ? fallback : value)),
    Effect.orElseSucceed(() => fallback),
  )

/** Each provider's key and models as the settings say now; the models' defaults are `AppSettings`'. */
export const keys: Effect.Effect<Vendors.Keys> = Effect.all({
  gemini: key("GOOGLE_API_KEY"),
  groq: key("GROQ_API_KEY"),
  groqAnalysisModel: text("GROQ_ANALYSIS_MODEL", "openai/gpt-oss-120b"),
  groqParsingModel: text("GROQ_PARSING_MODEL", "openai/gpt-oss-20b"),
  openrouter: key("OPENROUTER_API_KEY"),
  openrouterAnalysisModel: text("OPENROUTER_ANALYSIS_MODEL", "nvidia/nemotron-3.5-super-vl:free"),
  openrouterParsingModel: text("OPENROUTER_PARSING_MODEL", "nvidia/nemotron-3.5-super-vl:free"),
})

export const AiLive = Layer.effect(
  AnalysisModel,
  Effect.gen(function* () {
    const http = Layer.succeed(HttpClient.HttpClient, yield* HttpClient.HttpClient)
    const rests = yield* Routed.cooldowns
    return Routed.make(
      Effect.map(keys, (found) => Vendors.vendors(found, http)),
      Vendors.SETTINGS,
      rests,
    )
  }),
)
