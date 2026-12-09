import { ErrorCode, Remedy } from "@fo/domain"
import { Schema } from "effect"

/**
 * A failure as every inbound adapter reports it: what went wrong, which
 * condition, and what can be done. Any condition, so it reads whatever the
 * Python app sends; an endpoint declares its own conditions in `Errors.ts`.
 */
export const ErrorBody = Schema.Struct({
  detail: Schema.String,
  code: ErrorCode,
  remedy: Schema.NullOr(Remedy),
}).annotate({ identifier: "ErrorBody" })

export type ErrorBody = typeof ErrorBody.Type
