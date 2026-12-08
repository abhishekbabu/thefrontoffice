import { ErrorCode } from "@fo/domain"
import { Schema } from "effect"

/** The one thing worth offering for a failure: `Remedy` in `adapters/inbound/remedies.py`. */
export class Remedy extends Schema.Class<Remedy>("@fo/api/Remedy")({
  action: Schema.Literals(["authorize", "renew", "settings", "retry", "link"]),
  label: Schema.String,
  url: Schema.String,
  platform: Schema.String,
  command: Schema.String,
}) {}

/** A failure as every inbound adapter reports it: what went wrong, which condition, and what can be done. */
export class ErrorBody extends Schema.Class<ErrorBody>("@fo/api/ErrorBody")({
  detail: Schema.String,
  code: ErrorCode,
  remedy: Schema.NullOr(Remedy),
}) {}
