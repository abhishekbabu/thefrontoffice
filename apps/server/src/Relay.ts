import { decodeCondition, decodeSuccess, ErrorBody, Errors, successStatus } from "@fo/api"
import type { PlatformUnavailableError } from "@fo/domain"
import { Config, Context, Effect, Layer, Option, Schema, SchemaIssue } from "effect"
import { HttpServerResponse } from "effect/http"
import type { HttpApiEndpoint } from "effect/http-api"
import { V1, type V1Request, type V1Response } from "./V1"

/**
 * What a body the contract does not read does to the request: `strict` (the
 * default, for development) answers 500 saying where it differs, so a
 * mismatch cannot go unnoticed; `warn` logs it and passes the Python app's
 * body on, so the page still gets what Python said.
 */
export class Contract extends Context.Service<Contract, { readonly strict: boolean }>()("@fo/server/Contract") {
  /** `FO_CONTRACT`: `strict` or `warn`. */
  static readonly layer = Layer.effect(
    Contract,
    Effect.map(
      Config.Literals(["strict", "warn"], "FO_CONTRACT").pipe(Config.withDefault("strict" as const)),
      (mode) => ({ strict: mode === "strict" }),
    ),
  )
}

const isSuccess = (answer: V1Response) => answer.status >= 200 && answer.status < 300

/** The part of a handler's request a relay reads: which endpoint it is. */
export interface Endpointed {
  readonly endpoint: HttpApiEndpoint.Top
}

const describe = (endpoint: HttpApiEndpoint.Top) => `${endpoint.method} ${endpoint.path}`

/** The Python app's answer passed on as it was, at `status`. */
const passOn = (answer: V1Response, status = answer.status) =>
  typeof answer.body === "string"
    ? HttpServerResponse.text(answer.body, { status, contentType: answer.headers["content-type"] })
    : HttpServerResponse.jsonUnsafe(answer.body, { status })

/** A body that does not fit the contract, said where it differs. */
const mismatch = (endpoint: HttpApiEndpoint.Top, what: string, issue: SchemaIssue.Issue) =>
  `The Python app answered ${describe(endpoint)} with ${what} the contract does not read: ${SchemaIssue.makeFormatterDefault()(issue)}`

/**
 * One v2 endpoint answered by the Python app through its v1 route.
 *
 * A success is decoded with the endpoint's own success schema, no field more
 * or less, so the contract is checked against every real answer. A failure's
 * `ErrorBody` is decoded to the condition the endpoint declares, which the
 * server then answers at the contract's status. Anything else (a condition
 * the endpoint does not declare, a body that is not an `ErrorBody`, a
 * redirect) goes back as Python sent it, logged where it is a gap in the contract.
 *
 * `then` is read once `call` succeeds, and answers in its place: a v2 write
 * that answers with what it changed, where the v1 write answers less.
 */
const relayWith =
  (v1: V1["Service"], strict: boolean) =>
  <A, E>(
    request: Endpointed,
    call: V1Request,
    then?: V1Request,
  ): Effect.Effect<A | HttpServerResponse.HttpServerResponse, E> =>
    Effect.gen(function* () {
      const { endpoint } = request
      const called = yield* Effect.result(v1.call(call))
      if (called._tag === "Failure") return answered(called.failure)
      const first = called.success
      const read = then !== undefined && isSuccess(first) ? yield* Effect.result(v1.call(then)) : undefined
      if (read?._tag === "Failure") return answered(read.failure)
      const answer = read?.success ?? first
      if (isSuccess(answer)) {
        const decoded = yield* Effect.result(decodeSuccess(endpoint)(answer.body))
        if (decoded._tag === "Success") {
          // SAFETY: decoded by the endpoint's own success schemas, whose union is `A`.
          return decoded.success as A
        }
        const detail = mismatch(endpoint, "a body", decoded.failure.issue)
        if (strict) {
          yield* Effect.logError(detail)
          return HttpServerResponse.jsonUnsafe(ErrorBody.make({ detail, code: "error", remedy: null }), { status: 500 })
        }
        yield* Effect.logWarning(detail)
        return passOn(answer, successStatus(endpoint))
      }
      const body = Schema.decodeUnknownOption(ErrorBody)(answer.body)
      if (body._tag === "None") return passOn(answer)
      const error = decodeCondition(endpoint)(answer.body)
      if (Option.isNone(error)) {
        yield* Effect.logWarning(`${describe(endpoint)} answered ${body.value.code}, which it does not declare.`)
        return passOn(answer)
      }
      // SAFETY: decoded by one of the schemas the endpoint declares, whose union is `E`.
      return yield* Effect.fail(error.value as E)
    })

/** `relay`, bound to the Python app and the contract mode the server runs with. */
export class Relay extends Context.Service<Relay, { readonly relay: ReturnType<typeof relayWith> }>()(
  "@fo/server/Relay",
) {
  static readonly layer = Layer.effect(
    Relay,
    Effect.gen(function* () {
      const v1 = yield* V1
      const { strict } = yield* Contract
      return { relay: relayWith(v1, strict) }
    }),
  ).pipe(Layer.provide(Contract.layer))
}

/** The Python app unreachable, said as every endpoint can: its `ErrorBody` at 503. */
const answered = (error: PlatformUnavailableError) =>
  HttpServerResponse.jsonUnsafe(Schema.encodeSync(Errors.PlatformUnavailable)(error), { status: 503 })
