import { Config, ConfigProvider, Context, Effect, FileSystem, Layer, Option, Redacted, Schedule, Stream, SubscriptionRef } from "effect"
import { Settings } from "./Settings"

/**
 * The settings in force, and every change to them: the `settings` singleton
 * of `config/settings.py`, reloaded in place.
 *
 * Read from the environment over `.env`, as pydantic-settings reads them: a
 * variable set in the environment wins, and `KEY=` in the file is how people
 * write "I do not use this", so it reads as unset. Until Phase 6 the Python
 * app is the only writer of `.env` (`PUT /api/settings`), so this server
 * watches the file and reloads when it changes rather than writing it.
 */
export class AppConfig extends Context.Service<
  AppConfig,
  {
    /** The settings now. */
    readonly current: Effect.Effect<Settings>
    /** The settings now, then each time `.env` changes them. */
    readonly changes: Stream.Stream<Settings>
  }
>()("@fo/config/AppConfig") {
  /** The settings `provider` gives. */
  // Beneath an empty record, so a provider holding no setting at all still reads as every default.
  static readonly read = (provider: ConfigProvider.ConfigProvider) =>
    Config.schema(Settings).parse(ConfigProvider.orElse(provider, ConfigProvider.fromUnknown({})))

  /**
   * The settings from the environment over the `.env` at `path`, reloaded
   * whenever the file changes. A malformed file fails the server at start, as
   * pydantic-settings does; a malformed edit later is logged and the settings
   * in force kept.
   */
  static readonly layer = (options: { readonly path: string; readonly env?: Record<string, string> }) =>
    Layer.effect(
      AppConfig,
      Effect.gen(function* () {
        const fs = yield* FileSystem.FileSystem
        const environment = ConfigProvider.fromEnv(options.env === undefined ? {} : { env: options.env })
        const load = Effect.gen(function* () {
          const contents = yield* fs.readFileString(options.path).pipe(Effect.orElseSucceed(() => ""))
          return yield* AppConfig.read(ConfigProvider.orElse(environment, ConfigProvider.fromDotEnvContents(contents)))
        })
        const ref = yield* SubscriptionRef.make(yield* load)
        const reload = load.pipe(
          Effect.flatMap((settings) => SubscriptionRef.set(ref, settings)),
          Effect.tap(() => Effect.logInfo(`Reloaded settings from ${options.path}`)),
          Effect.catch((error) => Effect.logWarning(`Kept the settings in force: ${options.path} does not read`, error)),
        )
        yield* fs.watch(options.path).pipe(
          Stream.debounce("100 millis"),
          Stream.runForEach(() => reload),
          // A file that is not there yet is watched again later, once Python may have written it.
          Effect.retry(Schedule.spaced("30 seconds")),
          Effect.forkScoped,
        )
        return { current: SubscriptionRef.get(ref), changes: SubscriptionRef.changes(ref) }
      }),
    )

  /** Fixed settings, for a test or a process that never reloads. */
  static readonly layerFixed = (settings: Settings) =>
    Layer.succeed(AppConfig, { current: Effect.succeed(settings), changes: Stream.make(settings) })
}

/** Whether a secret is set; the value itself never leaves the process. */
export const present = (secret: Option.Option<Redacted.Redacted<string>> | Redacted.Redacted<string> | undefined): boolean => {
  const value = Option.isOption(secret) ? Option.getOrUndefined(secret) : secret
  return value !== undefined && Redacted.value(value).trim() !== ""
}
