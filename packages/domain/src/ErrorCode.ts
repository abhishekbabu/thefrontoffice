import { Schema } from "effect"

/**
 * Every condition an inbound adapter can tell apart, and so offer a remedy for.
 * The same closed set as `ErrorCode` in `domain/errors.py`, so a body either side
 * writes decodes on the other.
 */
export const ErrorCode = Schema.Literals([
  "error",
  "platform_unavailable",
  "capture_required",
  "session_expired",
  "unknown_competition",
  "not_configured",
  "unsupported",
  "subject_gone",
  "item_decision",
  "ai_unavailable",
  "ai_key_invalid",
  "ai_quota",
  "ai_failed",
  "login_required",
  "access_not_approved",
  "chat_expired",
  "not_found",
  "invalid_request",
  "unknown_setting",
  "settings_unwritable",
  "trading_closed",
  "cache_unwritable",
  "platform_error",
])

export type ErrorCode = typeof ErrorCode.Type
