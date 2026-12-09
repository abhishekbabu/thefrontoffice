import { Config, Context, Effect, Layer, Schema } from "effect"

/**
 * Which cached keys this server may write: the single-writer rule of the
 * migration plan (section 3.1). The Python app memoises every row it reads,
 * so a row written behind it goes unseen until it restarts; each key
 * therefore has one writing process, and until a phase hands a scope to this
 * server that process is Python.
 *
 * Read from `FO_TS_WRITES`: patterns `<cache>/<key glob>`, comma separated,
 * where `<cache>` is a cache's name (`fpl`, `sleeper`, `espn`, `yahoo`,
 * `answers`, `items`) and `*` matches any run of characters. A phase that
 * moves the Premier League over writes `fpl/*,items/*:premier-league-fpl:*,items/fpl-xp:*`.
 * Unset, this server writes nothing.
 */

/** One rule: a cache, and the keys in it this server writes. */
export interface Rule {
  readonly cache: string
  readonly keys: RegExp
}

/** A key pattern as a whole-key regular expression: `*` is any run, everything else literal. */
const glob = (pattern: string): RegExp =>
  new RegExp(`^${pattern.split("*").map((part) => part.replace(/[.+?^${}()|[\]\\]/g, "\\$&")).join(".*")}$`)

/** A pattern that names no cache. */
export class CacheWritesError extends Schema.TaggedError<CacheWritesError>()("CacheWritesError", { pattern: Schema.String }) {
  override get message(): string {
    return `FO_TS_WRITES: "${this.pattern}" is not <cache>/<key glob>`
  }
}

/** The rules a `FO_TS_WRITES` value says. */
export const parse = (text: string): Effect.Effect<ReadonlyArray<Rule>, CacheWritesError> =>
  Effect.forEach(
    text
      .split(",")
      .map((part) => part.trim())
      .filter((part) => part !== ""),
    (pattern) => {
      const slash = pattern.indexOf("/")
      return slash <= 0 || slash === pattern.length - 1
        ? Effect.fail(new CacheWritesError({ pattern }))
        : Effect.succeed({ cache: pattern.slice(0, slash), keys: glob(pattern.slice(slash + 1)) })
    },
  )

/** The rules in force; none unless a layer says, so a test or a fresh server writes nothing. */
export const CacheWrites = Context.Reference<ReadonlyArray<Rule>>("@fo/platforms/CacheWrites", { defaultValue: () => [] })

/** Whether `rules` let this server write `key` in the cache named `cache`. */
export const owns = (rules: ReadonlyArray<Rule>, cache: string, key: string): boolean =>
  rules.some((rule) => rule.cache === cache && rule.keys.test(key))

/** The rules `FO_TS_WRITES` says; none where it is unset. */
export const layerConfig = Layer.effect(
  CacheWrites,
  Config.String("FO_TS_WRITES").pipe(Config.withDefault(""), Effect.flatMap(parse)),
)
