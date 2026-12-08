import { ErrorBody, Remedy } from "@fo/api"
import type { ErrorCode, Failure } from "@fo/domain"
import { HttpServerResponse } from "effect/http"

/**
 * Each condition's status where it is not 400: `STATUS` in `web/api.py`. A name
 * nothing answers to, a request refused unread, a fault of this server's, the
 * model's, or a platform that is down.
 */
const STATUS: Partial<Record<ErrorCode, number>> = {
  unknown_competition: 404,
  not_found: 404,
  chat_expired: 404,
  invalid_request: 422,
  settings_unwritable: 500,
  ai_failed: 502,
  platform_unavailable: 503,
}

const SETTINGS = "Open Settings"

/** The one thing worth offering for a condition: the part of `REMEDIES` in `remedies.py` ported so far. */
const REMEDIES: Partial<Record<ErrorCode, Remedy>> = {
  not_configured: new Remedy({
    action: "settings",
    label: SETTINGS,
    url: "",
    platform: "",
    command: "Set it in .env; `just doctor` shows what is set.",
  }),
  platform_unavailable: new Remedy({ action: "retry", label: "Try again", url: "", platform: "", command: "" }),
}

/** A failure as the client reads every one: its `ErrorBody`, at its condition's status unless `status` says. */
export const failure = (error: Failure, status?: number): HttpServerResponse.HttpServerResponse =>
  HttpServerResponse.jsonUnsafe(
    new ErrorBody({ detail: error.detail, code: error.code, remedy: REMEDIES[error.code] ?? null }),
    { status: status ?? STATUS[error.code] ?? 400 },
  )
