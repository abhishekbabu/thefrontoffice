import type { ErrorCode } from "@fo/domain"
import { Schema } from "effect"

/** A Fantasy Premier League API call failed: `FPLAPIError`. */
export class FplError extends Schema.TaggedError<FplError>()("FplError", { detail: Schema.String }) {
  get code(): ErrorCode {
    return "error"
  }
}

/** The game is down or not answering, often while a gameweek is being updated: `FPLUnavailableError`. */
export class FplUnavailableError extends Schema.TaggedError<FplUnavailableError>()("FplUnavailableError", {
  reason: Schema.String,
}) {
  get code(): ErrorCode {
    return "platform_unavailable"
  }

  get detail(): string {
    return `FPL is not responding (${this.reason}). Usually clears in a few minutes.`
  }
}
