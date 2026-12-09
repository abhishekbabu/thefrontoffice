import { Effect, Schema, SchemaGetter, SchemaIssue } from "effect"

/**
 * Every setting the app reads, one field per environment variable:
 * `AppSettings` in `config/settings.py`. Everything said about a setting is
 * said on its field — its group, whether it is a secret, whether it names a
 * path on this machine, which of its group's modes it serves — as a `setting`
 * annotation, so nothing keeps a list beside it.
 *
 * Fields are named as the TypeScript side reads them and encoded as the
 * variables a person types: `geminiApiKey` reads `GOOGLE_API_KEY`. A secret
 * decodes to a `Redacted`, which prints as `<redacted>` wherever it is logged.
 */

/** Where a group sits on the Settings page: the accounts read, the models that judge, everything rarely touched. */
export type Section = "platforms" | "ai" | "advanced"

/** What a set of settings unlocks, for a person setting them up: `Group`. */
export interface Group {
  readonly id: string
  readonly title: string
  readonly note: string
  readonly section: Section
  /** The platform these settings read, where they read one. */
  readonly platform?: string
  /** The field choosing how the platform is read, where there is more than one way. */
  readonly switch?: string
  /** What to know about each of the switch's values, in its own order. */
  readonly modes?: ReadonlyArray<readonly [value: string, note: string]>
}

export const YAHOO: Group = {
  id: "yahoo",
  title: "NBA on Yahoo",
  note: "",
  section: "platforms",
  platform: "yahoo",
  switch: "yahooSource",
  modes: [
    [
      "oauth",
      "Needs a Yahoo developer app with Fantasy Sports read access and redirect URI https://localhost:8080, which Yahoo reviews before it answers. Until then, use session or browser.",
    ],
    ["browser", "The sync bookmark, run on a Yahoo Fantasy page, sends your leagues here."],
    ["session", "This server reads Yahoo with your signed-in session cookie."],
  ],
}
export const SLEEPER: Group = {
  id: "sleeper",
  title: "NFL on Sleeper",
  note: "No key needed: just the username your leagues are under.",
  section: "platforms",
  platform: "sleeper",
}
export const FPL: Group = {
  id: "fpl",
  title: "Fantasy Premier League",
  note: "The entry id is the number in your points page's URL: fantasy.premierleague.com/entry/<THIS>/event/1",
  section: "platforms",
  platform: "fpl",
}
export const AI: Group = {
  id: "ai",
  title: "Model providers",
  note: "Optional, and free to start. Any one key turns on judging the to-do list and the wire, and asking about a player. With several, each backs up the one before when its free quota runs out: Gemini, then Groq, then OpenRouter.",
  section: "ai",
}
export const TRACING: Group = {
  id: "tracing",
  title: "Tracing",
  note: "Optional. Nothing is sent without a token. Prompts carry your roster and leagues, so they are sent only if you turn that on.",
  section: "advanced",
}
export const ADVANCED: Group = {
  id: "advanced",
  title: "Files and server",
  note: "Rarely worth changing. Each field shows the value in force.",
  section: "advanced",
}

/** Platforms in the order the rail lists their competitions, then models, then what is rarely touched. */
export const GROUPS: ReadonlyArray<Group> = [YAHOO, SLEEPER, FPL, AI, TRACING, ADVANCED]

/** What is said about one setting. */
export interface About {
  readonly group: Group
  /** Its value must never leave the process: only whether it is set. */
  readonly secret?: boolean
  /** It names a path on this machine. */
  readonly local?: boolean
  /** The switch's value it is needed under; needed whatever the switch reads where absent. */
  readonly mode?: string
  /** What it does, where its name alone would mislead. */
  readonly hint?: string
  /** What it turns on, by name, for a status line listing what is set. */
  readonly unlocks?: string
}

const about = <S extends Schema.Top>(schema: S, setting: About): S["Rebuild"] => schema.pipe(Schema.annotateKey({ setting }))

/** A setting with a default, used where the variable is absent or blank. */
const withDefault = <S extends Schema.Top & { readonly Encoded: string }>(schema: S, value: string) =>
  schema.pipe(Schema.withDecodingDefaultKey(Effect.succeed(value)))

/** A secret: absent where unset or blank, otherwise kept redacted. */
const secret = (setting: Omit<About, "secret">) => about(Schema.optionalKey(Schema.Redacted(Schema.String)), { ...setting, secret: true })

const text = (value: string, setting: About) => about(withDefault(Schema.String, value), setting)

const path = (value: string) => text(value, { group: ADVANCED, local: true })

const count = (value: string, minimum: number, setting: About) =>
  about(withDefault(Schema.NumberFromString.check(Schema.isInt(), Schema.isGreaterThanOrEqualTo(minimum)), value), setting)

/** A flag as pydantic reads one, in any case: `true`, `1`, `yes`, `on` and their opposites. */
const BooleanFromString = Schema.String.pipe(
  Schema.decodeTo(Schema.Boolean, {
    decode: SchemaGetter.transformEffect((text: string) => {
      const said = text.trim().toLowerCase()
      if (["true", "1", "yes", "on", "y", "t"].includes(said)) return Effect.succeed(true)
      if (["false", "0", "no", "off", "n", "f"].includes(said)) return Effect.succeed(false)
      return Effect.fail(new SchemaIssue.InvalidValue({ message: "not a boolean" }, text))
    }),
    encode: SchemaGetter.transform((flag: boolean) => String(flag)),
  }),
)

export const LOG_LEVELS = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] as const

/** `log_level=debug` in .env is read without forcing anyone to shout. */
const LogLevel = Schema.String.pipe(
  Schema.decodeTo(Schema.Literals(LOG_LEVELS), {
    decode: SchemaGetter.transform((level: string) => level.toUpperCase() as (typeof LOG_LEVELS)[number]),
    encode: SchemaGetter.transform((level: (typeof LOG_LEVELS)[number]): string => level),
  }),
)

const Fields = Schema.Struct({
  // ── Models: optional; without any key nothing needing one is offered ──
  geminiApiKey: secret({ group: AI, unlocks: "Gemini" }),
  groqApiKey: secret({ group: AI, unlocks: "Groq" }),
  groqAnalysisModel: text("openai/gpt-oss-120b", { group: AI }),
  groqParsingModel: text("openai/gpt-oss-20b", { group: AI }),
  openrouterApiKey: secret({ group: AI, unlocks: "OpenRouter" }),
  openrouterAnalysisModel: text("nvidia/nemotron-3.5-super-vl:free", { group: AI }),
  openrouterParsingModel: text("nvidia/nemotron-3.5-super-vl:free", { group: AI }),
  answerCacheDir: path(".answer_cache"),
  itemStateDir: path(".item_state"),

  // ── Yahoo ──
  yahooSource: about(withDefault(Schema.Literals(["oauth", "browser", "session"]), "oauth"), { group: YAHOO }),
  yahooSessionCookie: secret({ group: YAHOO, mode: "session" }),
  yahooClientId: secret({ group: YAHOO, mode: "oauth" }),
  yahooClientSecret: secret({ group: YAHOO, mode: "oauth" }),
  yahooRedirectUri: text("https://localhost:8080", { group: YAHOO, mode: "oauth" }),
  yahooTokenFile: path(".yahoofantasy"),
  yahooCacheDir: path(".yahoo_cache"),
  yahooMaxWeeklyAdds: count("3", 0, { group: YAHOO, hint: "Only for a league whose own weekly add limit Yahoo doesn't report." }),
  yahooSyncMinutes: count("30", 0, {
    group: YAHOO,
    hint: "Session: refreshed this often in the background. Browser: a sync this old is flagged. 0 turns it off.",
  }),

  // ── Sleeper, FPL, ESPN: public, no credentials ──
  sleeperUsername: about(Schema.optionalKey(Schema.String), { group: SLEEPER }),
  sleeperCacheDir: path(".sleeper_cache"),
  fplEntryId: about(Schema.optionalKey(Schema.NumberFromString.check(Schema.isInt(), Schema.isGreaterThan(0))), { group: FPL }),
  fplCacheDir: path(".fpl_cache"),
  espnCacheDir: path(".espn_cache"),

  // ── Telemetry: nothing is exported without a token ──
  logfireToken: secret({ group: TRACING }),
  logfireEnvironment: text("local", { group: TRACING }),
  logfireCapturePrompts: about(withDefault(BooleanFromString, "false"), { group: TRACING }),

  // ── Server ──
  offerWatchMinutes: count("120", 0, {
    group: ADVANCED,
    hint: "Trade offers waiting on you are looked at this often while the app runs. 0 turns it off.",
  }),
  logLevel: about(withDefault(LogLevel, "INFO"), { group: ADVANCED }),
  port: about(withDefault(Schema.NumberFromString.check(Schema.isInt(), Schema.isBetween({ minimum: 1, maximum: 65535 })), "8000"), {
    group: ADVANCED,
  }),
})

/** Each field's variable, where it is not the field's name in SCREAMING_SNAKE_CASE. */
const ALIASES: Readonly<Record<string, string>> = { geminiApiKey: "GOOGLE_API_KEY" }

/** The variable a field reads: what a person types, so every public surface names it. */
export const envVar = (field: string): string => ALIASES[field] ?? field.replace(/[A-Z]/g, (letter) => `_${letter}`).toUpperCase()

const FIELDS = Object.keys(Fields.fields) as ReadonlyArray<keyof typeof Fields.fields>

export const Settings = Fields.pipe(
  Schema.encodeKeys(Object.fromEntries(FIELDS.map((field) => [field, envVar(field)])) as { readonly [K in keyof typeof Fields.fields]: string }),
)
export type Settings = typeof Settings.Type

/** Every field, in declaration order. */
export const fields = (): ReadonlyArray<string> => FIELDS

/** What is said about `field`; a field declared without a group is a bug a test forbids. */
export const aboutField = (field: string): About => {
  const schema = (Fields.fields as Readonly<Record<string, Schema.Top>>)[field]
  const setting = schema === undefined ? undefined : Schema.resolveAnnotationsKey(schema)?.["setting"]
  if (setting === undefined) throw new Error(`Setting ${field} declares no group.`)
  return setting as About
}

/** Every variable the app reads, to its field. */
export const declared = (): ReadonlyMap<string, string> => new Map(FIELDS.map((field) => [envVar(field), field]))
