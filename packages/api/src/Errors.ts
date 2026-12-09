import * as Domain from "@fo/domain"
import { ErrorCode, Remedy } from "@fo/domain"
import { Schema, SchemaGetter } from "effect"
import { HttpApiSchema } from "effect/http-api"

/** A condition's fields as its class encodes them. */
interface Fields<Tag extends string> {
  readonly _tag: Tag
  readonly detail: string
  readonly remedy: typeof Remedy.Encoded | null
}

/**
 * One condition on the wire: the `ErrorBody` every adapter writes, with its
 * `code` fixed, decoded to the domain's tagged error and answered at `status`.
 * So the client gets the class back from a failed call, and the gateway turns
 * the Python app's body into it by decoding.
 */
const wire = <Self extends Domain.Failure, Tag extends string>(
  error: Schema.Codec<Self, Fields<Tag>>,
  tag: Tag,
  code: Self["code"],
  status: number,
) =>
  Schema.Struct({ detail: Schema.String, code: Schema.Literal(code), remedy: Schema.NullOr(Remedy) }).pipe(
    Schema.decodeTo(error, {
      decode: SchemaGetter.transform((body) => ({ _tag: tag, detail: body.detail, remedy: body.remedy })),
      encode: SchemaGetter.transform((fields) => ({ detail: fields.detail, code, remedy: fields.remedy })),
    }),
    HttpApiSchema.status(status),
  )

// Statuses as `STATUS` in `web/api.py`: a name nothing answers to (or a
// capability the competition lacks) 404, a precondition the user fixes first
// 409, a request refused unread 422, a quota spent 429, a fault of this
// server's 500, of the model's or a platform's 502, a platform down 503.

export const NotFound = wire(Domain.NotFoundError, "NotFoundError", "not_found", 404)
export const UnknownCompetition = wire(
  Domain.UnknownCompetitionError,
  "UnknownCompetitionError",
  "unknown_competition",
  404,
)
export const ChatExpired = wire(Domain.ChatExpiredError, "ChatExpiredError", "chat_expired", 404)
export const Unsupported = wire(Domain.UnsupportedError, "UnsupportedError", "unsupported", 404)
export const TradingClosed = wire(Domain.TradingClosedError, "TradingClosedError", "trading_closed", 409)
export const SubjectGone = wire(Domain.SubjectGoneError, "SubjectGoneError", "subject_gone", 409)
export const ItemDecision = wire(Domain.ItemDecisionError, "ItemDecisionError", "item_decision", 409)
export const NotConfigured = wire(Domain.NotConfiguredError, "NotConfiguredError", "not_configured", 409)
export const LoginRequired = wire(Domain.LoginRequiredError, "LoginRequiredError", "login_required", 409)
export const SessionExpired = wire(Domain.SessionExpiredError, "SessionExpiredError", "session_expired", 409)
export const CaptureRequired = wire(Domain.CaptureRequiredError, "CaptureRequiredError", "capture_required", 409)
export const AccessNotApproved = wire(
  Domain.AccessNotApprovedError,
  "AccessNotApprovedError",
  "access_not_approved",
  409,
)
export const AiUnavailable = wire(Domain.AiUnavailableError, "AiUnavailableError", "ai_unavailable", 409)
export const AiKeyInvalid = wire(Domain.AiKeyInvalidError, "AiKeyInvalidError", "ai_key_invalid", 409)
export const InvalidRequest = wire(Domain.InvalidRequestError, "InvalidRequestError", "invalid_request", 422)
export const UnknownSetting = wire(Domain.UnknownSettingError, "UnknownSettingError", "unknown_setting", 422)
export const AiQuota = wire(Domain.AiQuotaError, "AiQuotaError", "ai_quota", 429)
export const SettingsUnwritable = wire(
  Domain.SettingsUnwritableError,
  "SettingsUnwritableError",
  "settings_unwritable",
  500,
)
export const CacheUnwritable = wire(Domain.CacheUnwritableError, "CacheUnwritableError", "cache_unwritable", 500)
export const AiFailed = wire(Domain.AiFailedError, "AiFailedError", "ai_failed", 502)
export const PlatformError = wire(Domain.PlatformError, "PlatformError", "platform_error", 502)
export const PlatformUnavailable = wire(
  Domain.PlatformUnavailableError,
  "PlatformUnavailableError",
  "platform_unavailable",
  503,
)

/** Every condition by its code, for whatever reads a body it did not declare (the gateway's checks). */
export const BY_CODE = {
  not_found: NotFound,
  unknown_competition: UnknownCompetition,
  chat_expired: ChatExpired,
  unsupported: Unsupported,
  trading_closed: TradingClosed,
  subject_gone: SubjectGone,
  item_decision: ItemDecision,
  not_configured: NotConfigured,
  login_required: LoginRequired,
  session_expired: SessionExpired,
  capture_required: CaptureRequired,
  access_not_approved: AccessNotApproved,
  ai_unavailable: AiUnavailable,
  ai_key_invalid: AiKeyInvalid,
  invalid_request: InvalidRequest,
  unknown_setting: UnknownSetting,
  ai_quota: AiQuota,
  settings_unwritable: SettingsUnwritable,
  cache_unwritable: CacheUnwritable,
  ai_failed: AiFailed,
  platform_error: PlatformError,
  platform_unavailable: PlatformUnavailable,
} as const satisfies Partial<Record<ErrorCode, Schema.Top>>

/** The model's failures, which any route that asks it can answer with. */
export const AiErrors = [AiKeyInvalid, AiQuota, AiFailed] as const

/** What reading any league can fail with once it is opened: credentials, the platform, the cache. */
export const LeagueErrors = [
  NotFound,
  NotConfigured,
  LoginRequired,
  SessionExpired,
  CaptureRequired,
  AccessNotApproved,
  PlatformError,
  PlatformUnavailable,
  CacheUnwritable,
] as const
