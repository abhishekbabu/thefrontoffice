import { Config, Context, Effect, Layer, Option, Redacted } from "effect"
import { Otlp } from "effect/observability"

/**
 * Tracing and logs, exported to Logfire over OTLP: `config/telemetry.py`.
 *
 * Inert without a token: no exporter is installed and no request is made, so
 * a fresh clone, CI and the test suite need no secret. With one, every
 * `Effect.fn` span, the `HttpClient` and `HttpApi` spans Effect records
 * itself, and every log line go to Logfire. No span is opened by hand
 * anywhere else.
 *
 * Prompt text is the exception: a prompt carries the person's roster and
 * leagues, so it is exported only under `LOGFIRE_CAPTURE_PROMPTS`, which the
 * model adapters read through `CapturePrompts`.
 */

/** Whether prompt and completion text may be exported with a model call's span. Off unless set. */
export const CapturePrompts = Context.Reference<boolean>("@fo/config/CapturePrompts", { defaultValue: () => false })

/**
 * Logfire's OTLP endpoint for a token: its region is in the token
 * (`pylf_v1_eu_…`), as the Python SDK reads it, and the US where it names none.
 */
export const endpoint = (token: Redacted.Redacted<string>): string => {
  const region = /^pylf_v\d+_([a-z]+)_/.exec(Redacted.value(token))?.[1] ?? "us"
  return `https://logfire-${region}.pydantic.dev`
}

/**
 * Tracing for the process named `serviceName`, so traces from the server and
 * a script stay separable in one project. Needs an `HttpClient` to export through.
 */
export const layer = (serviceName: string) =>
  Layer.unwrap(
    Effect.gen(function* () {
      const token = yield* Config.option(Config.Redacted("LOGFIRE_TOKEN"))
      const environment = yield* Config.String("LOGFIRE_ENVIRONMENT").pipe(Config.withDefault("local"))
      const capture = yield* Config.Boolean("LOGFIRE_CAPTURE_PROMPTS").pipe(Config.withDefault(false))
      const prompts = Layer.succeed(CapturePrompts, capture)
      if (Option.isNone(token)) return prompts
      yield* Effect.logInfo(`Telemetry enabled for ${serviceName} (${environment})`)
      if (capture) yield* Effect.logWarning("LOGFIRE_CAPTURE_PROMPTS is on: prompt and completion text will be sent to Logfire.")
      return Layer.merge(
        prompts,
        Otlp.layerProtobuf({
          baseUrl: endpoint(token.value),
          headers: { authorization: Redacted.value(token.value) },
          resource: { serviceName, attributes: { "deployment.environment.name": environment } },
        }),
      )
    }),
  )
