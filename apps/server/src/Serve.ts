import { Golden, Port } from "@fo/api"
import { Capabilities } from "@fo/application"
import { type Failure, type PortName, type Provider, UnsupportedError } from "@fo/domain"
import { Context, Effect, Layer, Option } from "effect"
import type { HttpServerResponse } from "effect/http"
import type { HttpApiEndpoint } from "effect/http-api"
import { failure, STATUS } from "./Failures"
import { PortMatrix } from "./PortMatrix"
import { Registry } from "./Registry"
import { Relay } from "./Relay"
import { V1, type V1Request } from "./V1"

/** The part of a handler's request serving reads: which endpoint, its group, and the entry its path names. */
export interface Addressed {
  readonly endpoint: HttpApiEndpoint.Top
  readonly group: { readonly annotations: Context.Context<never> }
  readonly params: { readonly competition: string; readonly platform: string }
}

/** What a ported endpoint answers with, from the provider: none where the port it reads is not answered here. */
export type Answer<A> = (provider: Provider) => Option.Option<Effect.Effect<A, Failure>>

/** The port an endpoint needs (`Requires`), where it or its group names one: the endpoint's own first. */
const portOf = (request: Addressed): PortName | undefined => {
  const port = Context.getOrElse(request.endpoint.annotations, Port, () => "") || Context.getOrElse(request.group.annotations, Port, () => "")
  return port === "" ? undefined : (port as PortName)
}

/** An answer as the client reads it: its status, and its body as JSON. */
interface Said {
  readonly status: number
  readonly body: unknown
}

const json = (value: unknown): unknown => JSON.parse(JSON.stringify(value)) as unknown

/** What a failure answers: its `ErrorBody` at its status, as `failure` writes it. */
const failed = (error: Failure): Said => ({
  status: STATUS[error.code] ?? 400,
  body: json({ detail: error.detail, code: error.code }),
})

const brief = (value: unknown) => {
  const text = JSON.stringify(value) ?? "undefined"
  return text.length > 160 ? `${text.slice(0, 157)}...` : text
}

/**
 * Serving a ported read: the provider's answer where the port matrix lists
 * the (endpoint, entry) pair and the registry has the entry, else the Python
 * app's through `relay`. A port the competition lacks is `unsupported`, as
 * Python refuses it; one it has but this server does not answer yet is
 * Python's to answer. In shadow mode (`FO_SHADOW`) the Python app is asked
 * too, and any difference logged with the JSON path where the two part.
 */
export class Serve extends Context.Service<
  Serve,
  {
    readonly serve: <A, E>(
      request: Addressed,
      name: string,
      answer: Answer<A>,
      call: V1Request,
      /** Read once `call` succeeds, answering in its place where the Python app answers it (`relay`'s `then`). */
      then?: V1Request,
    ) => Effect.Effect<A | HttpServerResponse.HttpServerResponse, E>
  }
>()("@fo/server/Serve") {
  static readonly layer = Layer.effect(
    Serve,
    Effect.gen(function* () {
      const matrix = yield* PortMatrix
      const registry = yield* Registry
      const { relay } = yield* Relay
      const v1 = yield* V1

      /** Ask the Python app the same and say where its answer parts from this one. */
      const compare = (name: string, key: string, call: V1Request, ours: Said) =>
        Effect.gen(function* () {
          const theirs = yield* Effect.result(v1.call(call))
          if (theirs._tag === "Failure") {
            return yield* Effect.logWarning(`shadow ${name}@${key}: the Python app did not answer ${call.path}`)
          }
          const python = theirs.success
          const body = ours.status >= 400 && typeof python.body === "object" && python.body !== null
            ? { detail: (python.body as Record<string, unknown>)["detail"], code: (python.body as Record<string, unknown>)["code"] }
            : python.body
          const parted = python.status !== ours.status
            ? Option.some({ path: "status", left: ours.status, right: python.status })
            : Golden.firstDifference(ours.body, body)
          yield* Option.match(parted, {
            onNone: () => Effect.logInfo(`shadow ${name}@${key}: same as Python (${call.path})`),
            onSome: (difference) =>
              Effect.logWarning(
                `shadow ${name}@${key}: differs from Python at ${difference.path} (${call.path}): here ${brief(difference.left)}, Python ${brief(difference.right)}`,
              ),
          })
        })

      const serve = <A, E>(
        request: Addressed,
        name: string,
        answer: Answer<A>,
        call: V1Request,
        then?: V1Request,
      ): Effect.Effect<A | HttpServerResponse.HttpServerResponse, E> =>
        Effect.gen(function* () {
          const { competition, platform } = request.params
          const key = `${competition}-${platform}`
          const entry = registry.find(competition, platform)
          if (!matrix.serves(name, key) || Option.isNone(entry)) return yield* relay<A, E>(request, call, then)
          const port = portOf(request)
          const lacking = port !== undefined && !entry.value.offers.has(port)
          const unsupported = (refused: PortName) =>
            new UnsupportedError({ detail: `${entry.value.label} does not support ${Capabilities.refusal(refused)}.` })
          const provider = lacking ? undefined : yield* Effect.result(entry.value.open)
          const answering: Option.Option<Effect.Effect<A, Failure>> =
            provider === undefined
              ? Option.some(Effect.fail(unsupported(port as PortName)))
              : provider._tag === "Failure"
                ? Option.some(Effect.fail(provider.failure))
                : answer(provider.success)
          if (Option.isNone(answering)) return yield* relay<A, E>(request, call, then)
          const result = yield* Effect.result(answering.value)
          if (matrix.shadow) {
            const said = result._tag === "Success" ? { status: 200, body: json(result.success) } : failed(result.failure)
            yield* compare(name, key, call, said)
          }
          return result._tag === "Success" ? result.success : failure(result.failure)
        })

      return { serve }
    }),
  )
}

/**
 * A read nothing here answers yet: refused as Python refuses it where the
 * competition lacks its port, else the Python app's. Listed in the port
 * matrix, an entry without the port never reaches the Python app.
 */
export const unanswered: Answer<never> = () => Option.none()
