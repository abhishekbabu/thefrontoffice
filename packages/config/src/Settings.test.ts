import { assert, describe, it } from "@effect/vitest"
import { ConfigProvider, Effect, Option, Redacted } from "effect"
import { AppConfig, present } from "./AppConfig"
import * as Settings from "./Settings"

/** Placeholders, plainly fake: a secret must never appear in what is printed. */
const FAKE_KEY = "x".repeat(8)
const FAKE_COOKIE = "y".repeat(8)

const read = (env: Record<string, string>) => AppConfig.read(ConfigProvider.fromEnv({ env }))

describe("the settings, read as pydantic-settings reads them", () => {
  it.effect("fills every default where nothing is set", () =>
    Effect.gen(function* () {
      const settings = yield* read({})

      assert.strictEqual(settings.fplCacheDir, ".fpl_cache")
      assert.strictEqual(settings.itemStateDir, ".item_state")
      assert.strictEqual(settings.yahooSource, "oauth")
      assert.strictEqual(settings.yahooSyncMinutes, 30)
      assert.strictEqual(settings.port, 8000)
      assert.strictEqual(settings.logLevel, "INFO")
      assert.isFalse(settings.logfireCapturePrompts)
      assert.isUndefined(settings.geminiApiKey)
      assert.isUndefined(settings.fplEntryId)
    }))

  it.effect("reads each variable a person types, a blank one as unset", () =>
    Effect.gen(function* () {
      const settings = yield* read({
        GOOGLE_API_KEY: "x".repeat(8),
        GROQ_API_KEY: "",
        FPL_ENTRY_ID: "1001",
        YAHOO_SOURCE: "session",
        LOG_LEVEL: "debug",
        LOGFIRE_CAPTURE_PROMPTS: "True",
        PORT: "8123",
      })

      assert.isTrue(present(settings.geminiApiKey))
      assert.isFalse(present(settings.groqApiKey))
      assert.strictEqual(settings.fplEntryId, 1001)
      assert.strictEqual(settings.yahooSource, "session")
      assert.strictEqual(settings.logLevel, "DEBUG")
      assert.isTrue(settings.logfireCapturePrompts)
      assert.strictEqual(settings.port, 8123)
    }))

  it.effect("never prints a secret's value", () =>
    Effect.gen(function* () {
      const settings = yield* read({ GOOGLE_API_KEY: FAKE_KEY, YAHOO_SESSION_COOKIE: FAKE_COOKIE })
      const printed = `${String(settings.geminiApiKey)} ${JSON.stringify(settings)} ${Redacted.isRedacted(settings.yahooSessionCookie)}`

      assert.notInclude(printed, FAKE_KEY)
      assert.notInclude(printed, FAKE_COOKIE)
      assert.strictEqual(settings.geminiApiKey === undefined ? "" : Redacted.value(settings.geminiApiKey), FAKE_KEY)
      assert.isTrue(present(Option.fromNullishOr(settings.yahooSessionCookie)))
    }))

  it.effect("refuses a value its setting cannot hold", () =>
    Effect.gen(function* () {
      for (const env of [{ FPL_ENTRY_ID: "0" }, { PORT: "70000" }, { YAHOO_SOURCE: "fax" }, { LOGFIRE_CAPTURE_PROMPTS: "maybe" }, { LOG_LEVEL: "loud" }]) {
        const error = yield* Effect.flip(read(env))
        assert.strictEqual(error._tag, "ConfigError", JSON.stringify(env))
      }
    }))
})

describe("what is said about each setting, on its field", () => {
  it.effect("names the variable each field reads", () =>
    Effect.sync(() => {
      assert.strictEqual(Settings.envVar("geminiApiKey"), "GOOGLE_API_KEY")
      assert.strictEqual(Settings.envVar("yahooSessionCookie"), "YAHOO_SESSION_COOKIE")
      assert.strictEqual(Settings.declared().get("FPL_ENTRY_ID"), "fplEntryId")
    }))

  it.effect("gives every field a group, and marks the secrets, paths and modes Python marks", () =>
    Effect.sync(() => {
      const about = Object.fromEntries(Settings.fields().map((field) => [Settings.envVar(field), Settings.aboutField(field)]))
      const secrets = Object.entries(about).filter(([, it]) => it.secret === true).map(([key]) => key)
      const local = Object.entries(about).filter(([, it]) => it.local === true).map(([key]) => key)

      assert.strictEqual(Settings.fields().length, 29)
      assert.sameMembers(secrets, [
        "GOOGLE_API_KEY",
        "GROQ_API_KEY",
        "OPENROUTER_API_KEY",
        "YAHOO_SESSION_COOKIE",
        "YAHOO_CLIENT_ID",
        "YAHOO_CLIENT_SECRET",
        "LOGFIRE_TOKEN",
      ])
      assert.sameMembers(local, ["ANSWER_CACHE_DIR", "ITEM_STATE_DIR", "YAHOO_TOKEN_FILE", "YAHOO_CACHE_DIR", "SLEEPER_CACHE_DIR", "FPL_CACHE_DIR", "ESPN_CACHE_DIR"])
      assert.strictEqual(about["YAHOO_SESSION_COOKIE"]?.mode, "session")
      assert.strictEqual(about["GOOGLE_API_KEY"]?.unlocks, "Gemini")
      assert.strictEqual(about["YAHOO_SOURCE"]?.group, Settings.YAHOO)
      assert.include(Settings.GROUPS, Settings.YAHOO)
      assert.throws(() => Settings.aboutField("nothing"), /declares no group/)
    }))
})
