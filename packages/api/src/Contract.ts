import { Option, Schema } from "effect"
import type { HttpApiEndpoint } from "effect/http-api"
import { Api } from "./Api"

/**
 * Reading an answer against the contract, for whatever holds one it did not
 * produce: the gateway, relaying the Python app, and the goldens, recorded
 * from it. Both read the same way, so a golden that decodes is an answer the
 * gateway passes.
 */

/** Every endpoint of an API, in no particular order. */
export const endpointsOf = (api: {
  readonly groups: Readonly<Record<string, { readonly endpoints: Readonly<Record<string, unknown>> }>>
}): ReadonlyArray<HttpApiEndpoint.Top> => {
  const { groups } = api
  // SAFETY: every value of a group's endpoint map is an endpoint.
  return Object.values(groups).flatMap((group) => Object.values(group.endpoints) as Array<HttpApiEndpoint.Top>)
}

/** An endpoint by its `group.endpoint` name: `week.current`. */
export const endpointNamed = (name: string): Option.Option<HttpApiEndpoint.Top> => {
  const [group, endpoint] = name.split(".")
  const groups: Readonly<Record<string, { readonly endpoints: Readonly<Record<string, unknown>> }>> = Api.groups
  const found = groups[group ?? ""]?.endpoints[endpoint ?? ""]
  // SAFETY: every value of a group's endpoint map is an endpoint.
  return Option.fromNullishOr(found as HttpApiEndpoint.Top | undefined)
}

/** Every condition an endpoint declares: its own, and those of the middleware in front of it. */
export const declaredErrors = (endpoint: HttpApiEndpoint.Top): ReadonlySet<Schema.Top> =>
  new Set([
    ...endpoint.error,
    ...[...endpoint.middlewares].flatMap((middleware) =>
      "error" in middleware && middleware.error instanceof Set
        ? [...(middleware.error as ReadonlySet<Schema.Top>)]
        : [],
    ),
  ])

/**
 * A failure's body as the condition the endpoint declares it, or none where
 * it declares no such condition: each declared schema tried in turn, since
 * each reads only its own code.
 */
export const decodeCondition =
  (endpoint: HttpApiEndpoint.Top) =>
  (body: unknown): Option.Option<unknown> => {
    for (const schema of declaredErrors(endpoint)) {
      // SAFETY: the contract's schemas need no services to decode.
      const decoded = Schema.decodeUnknownOption(schema as Schema.Codec<unknown, unknown>)(body)
      if (Option.isSome(decoded)) return decoded
    }
    return Option.none()
  }

/**
 * An endpoint's successes as one schema, read strictly: a field the contract
 * does not name is a mismatch, not something to drop, since it is a field the
 * client never sees.
 */
export const decodeSuccess = (endpoint: HttpApiEndpoint.Top) => {
  // SAFETY: the contract's schemas need no services to decode.
  const success = Schema.Union([...endpoint.success] as Array<Schema.Codec<unknown, unknown>>)
  const decode = Schema.decodeUnknownEffect(success)
  return (body: unknown) => decode(body, { onExcessProperty: "error", errors: "all" })
}

/**
 * The status a schema is answered at, where it names one: `HttpApiSchema.status`
 * keeps it on the schema's key context, or on the schema itself.
 */
export const statusOf = (schema: Schema.Top): number | undefined => {
  const status = schema.ast.context?.annotations?.["httpApiStatus"] ?? schema.ast.annotations?.["httpApiStatus"]
  return typeof status === "number" ? status : undefined
}

/** The status an endpoint answers a success with: 201 for a create, 202 for a run started, else 200. */
export const successStatus = (endpoint: HttpApiEndpoint.Top): number => {
  const [first] = endpoint.success
  return (first === undefined ? undefined : statusOf(first)) ?? 200
}
