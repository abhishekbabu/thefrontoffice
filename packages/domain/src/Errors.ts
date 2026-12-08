import { Schema } from "effect"
import type { ErrorCode } from "./ErrorCode"

/**
 * What every expected failure carries, whichever package raises it: the
 * condition, and a sentence for the person. The server turns it into an
 * `ErrorBody`; nothing else renders one.
 */
export interface Failure {
  readonly code: ErrorCode
  readonly detail: string
}

/** Something this machine has no credentials for: what to set. */
export class NotConfiguredError extends Schema.TaggedError<NotConfiguredError>()("NotConfiguredError", {
  what: Schema.String,
  requires: Schema.String,
}) {
  get code(): ErrorCode {
    return "not_configured"
  }

  get detail(): string {
    return `${this.what} is not configured: it needs ${this.requires}.`
  }
}
