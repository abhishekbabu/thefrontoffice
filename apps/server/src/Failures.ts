import { ErrorBody } from "@fo/api"
import { type ErrorCode, type Failure, Remedy } from "@fo/domain"
import { HttpServerResponse } from "effect/http"

/** Each condition's status: `STATUS` in `web/api.py`, as the contract declares them (`@fo/api` `Errors.ts`). */
export const STATUS: Partial<Record<ErrorCode, number>> = {
  unknown_competition: 404,
  not_found: 404,
  chat_expired: 404,
  unsupported: 404,
  trading_closed: 409,
  subject_gone: 409,
  item_decision: 409,
  not_configured: 409,
  login_required: 409,
  session_expired: 409,
  capture_required: 409,
  access_not_approved: 409,
  ai_unavailable: 409,
  ai_key_invalid: 409,
  invalid_request: 422,
  unknown_setting: 422,
  ai_quota: 429,
  settings_unwritable: 500,
  cache_unwritable: 500,
  ai_failed: 502,
  platform_error: 502,
  platform_unavailable: 503,
}

const SETTINGS = "Open Settings"

/** The one thing worth offering for a condition: the part of `REMEDIES` in `remedies.py` ported so far. */
const REMEDIES: Partial<Record<ErrorCode, Remedy>> = {
  not_configured: Remedy.make({
    action: "settings",
    label: SETTINGS,
    url: "",
    platform: "",
    command: "Set it in .env; `just doctor` shows what is set.",
  }),
  platform_unavailable: Remedy.make({ action: "retry", label: "Try again", url: "", platform: "", command: "" }),
}

/** A failure as the client reads every one: its `ErrorBody`, at its condition's status unless `status` says. */
export const failure = (error: Failure, status?: number): HttpServerResponse.HttpServerResponse =>
  HttpServerResponse.jsonUnsafe(
    ErrorBody.make({ detail: error.detail, code: error.code, remedy: REMEDIES[error.code] ?? null }),
    { status: status ?? STATUS[error.code] ?? 400 },
  )
