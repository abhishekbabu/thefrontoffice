import { Context, Effect, FileSystem, Layer, Path } from "effect"
import { declared } from "./Settings"

/**
 * The `.env` the settings are read from, as it stands on disk: the read half
 * of `config/env_file.py`. Read-only until Phase 6 of the migration: the
 * Python app writes the file (line by line, keeping comments), and `AppConfig`
 * reloads when it does.
 */

/** The key and raw value a line assigns; nothing for a blank line, a comment, or anything else. */
const assignment = (line: string): readonly [string, string] | undefined => {
  const stripped = line.trim()
  if (stripped === "" || stripped.startsWith("#") || !stripped.includes("=")) return undefined
  const at = stripped.indexOf("=")
  return [stripped.slice(0, at).trim(), stripped.slice(at + 1).trim()]
}

/**
 * A value as a dotenv parser reads it back: a double-quoted one with its
 * backslash escapes undone in one pass, a single-quoted one literally.
 */
export const unquote = (value: string): string => {
  const quote = value[0]
  if (value.length >= 2 && (quote === '"' || quote === "'") && value.endsWith(quote)) {
    const inner = value.slice(1, -1)
    return quote === '"' ? inner.replace(/\\(.)/g, "$1") : inner
  }
  return value
}

export class EnvFile extends Context.Service<
  EnvFile,
  {
    readonly path: string
    /**
     * The keys the file assigns and their values, in file order: none where it
     * is absent or unreadable, since the environment may carry every setting.
     * Never logged: it holds the secrets.
     */
    readonly values: Effect.Effect<ReadonlyMap<string, string>>
    /** Keys in the file no setting reads: a typo there is silent, since the setting keeps its default. */
    readonly unknown: Effect.Effect<ReadonlyArray<string>>
    /** Whether a save could write the file: it, or the folder that would hold it, is writable. */
    readonly writable: Effect.Effect<boolean>
  }
>()("@fo/config/EnvFile") {
  static readonly layer = (path: string) =>
    Layer.effect(
      EnvFile,
      Effect.gen(function* () {
        const fs = yield* FileSystem.FileSystem
        const paths = yield* Path.Path
        const values = fs.readFileString(path).pipe(
          Effect.map((text) => new Map(text.split(/\r?\n/).flatMap((line) => {
            const found = assignment(line)
            return found === undefined ? [] : [[found[0], unquote(found[1])] as const]
          }))),
          Effect.catchTag("PlatformError", (error) =>
            error.reason._tag === "NotFound"
              ? Effect.succeed(new Map<string, string>())
              : Effect.as(Effect.logWarning(`Could not read ${path}`, error.message), new Map<string, string>()),
          ),
        )
        const known = declared()
        const unknown = Effect.map(values, (found) => [...found.keys()].filter((key) => !known.has(key)))
        const canWrite = (target: string) =>
          fs.access(target, { writable: true }).pipe(
            Effect.as(true),
            Effect.orElseSucceed(() => false),
          )
        const writable = fs.exists(path).pipe(
          Effect.orElseSucceed(() => false),
          Effect.flatMap((exists) => canWrite(exists ? path : paths.dirname(path))),
        )
        return { path, values, unknown, writable }
      }),
    )
}
