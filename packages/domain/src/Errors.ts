import { Effect, Schema } from "effect"
import type { ErrorCode } from "./ErrorCode"
import { Remedy } from "./Remedy"

/**
 * What every expected failure carries, whichever package raises it: the
 * condition, and a sentence for the person. The server turns it into an
 * `ErrorBody`; nothing else renders one.
 */
export interface Failure {
  readonly code: ErrorCode
  readonly detail: string
}

/**
 * The fields of every condition below: the sentence, and what can be done.
 * The remedy is the inbound adapter's to choose (`remedies.py`), so a domain
 * failure is raised without one and the server adds it.
 */
const fields = {
  detail: Schema.String,
  remedy: Schema.NullOr(Remedy).pipe(Schema.withConstructorDefault(Effect.succeed(null))),
}

// One class per `ErrorCode` but the bare `"error"`, which no request raises
// (`PortInUseError` fails before the server serves). Each names its condition
// once, as `code`, which is what the wire and the client key on. Statuses are
// the HTTP contract's (`@fo/api` `Errors.ts`), not the domain's.

/** A name nothing answers to: a team, league, player, planned move or route. */
export class NotFoundError extends Schema.TaggedError<NotFoundError>()("NotFoundError", fields) {
  readonly code = "not_found" as const
}

/** No competition is registered under that (competition, platform) pair. */
export class UnknownCompetitionError extends Schema.TaggedError<UnknownCompetitionError>()(
  "UnknownCompetitionError",
  fields,
) {
  readonly code = "unknown_competition" as const
}

/** The server no longer holds that conversation: it restarted, or dropped it as the oldest. */
export class ChatExpiredError extends Schema.TaggedError<ChatExpiredError>()("ChatExpiredError", fields) {
  readonly code = "chat_expired" as const
}

/** The competition lacks the capability the route needs (its port is absent). */
export class UnsupportedError extends Schema.TaggedError<UnsupportedError>()("UnsupportedError", fields) {
  readonly code = "unsupported" as const
}

/** The league takes no trades now: past its deadline, or its season over. */
export class TradingClosedError extends Schema.TaggedError<TradingClosedError>()("TradingClosedError", fields) {
  readonly code = "trading_closed" as const
}

/** What a chat was about is no longer there to ask about. */
export class SubjectGoneError extends Schema.TaggedError<SubjectGoneError>()("SubjectGoneError", fields) {
  readonly code = "subject_gone" as const
}

/** A decision on a to-do item the item no longer allows. */
export class ItemDecisionError extends Schema.TaggedError<ItemDecisionError>()("ItemDecisionError", fields) {
  readonly code = "item_decision" as const
}

/** Something this machine has no credentials for: what to set. */
export class NotConfiguredError extends Schema.TaggedError<NotConfiguredError>()("NotConfiguredError", fields) {
  readonly code = "not_configured" as const

  /** `what` cannot be read until `requires` is set. */
  static of(what: string, requires: string): NotConfiguredError {
    return new NotConfiguredError({ detail: `${what} is not configured: it needs ${requires}.` })
  }
}

/** The platform needs its login run first. */
export class LoginRequiredError extends Schema.TaggedError<LoginRequiredError>()("LoginRequiredError", fields) {
  readonly code = "login_required" as const
}

/** The platform session the app reads with has expired. */
export class SessionExpiredError extends Schema.TaggedError<SessionExpiredError>()("SessionExpiredError", fields) {
  readonly code = "session_expired" as const
}

/** The platform is read from the browser sync, which has nothing for this yet. */
export class CaptureRequiredError extends Schema.TaggedError<CaptureRequiredError>()("CaptureRequiredError", fields) {
  readonly code = "capture_required" as const
}

/** The platform has not approved this application's API access. */
export class AccessNotApprovedError extends Schema.TaggedError<AccessNotApprovedError>()(
  "AccessNotApprovedError",
  fields,
) {
  readonly code = "access_not_approved" as const
}

/** No model can be called: no key is set. */
export class AiUnavailableError extends Schema.TaggedError<AiUnavailableError>()("AiUnavailableError", fields) {
  readonly code = "ai_unavailable" as const
}

/** The model's provider refused the key. */
export class AiKeyInvalidError extends Schema.TaggedError<AiKeyInvalidError>()("AiKeyInvalidError", fields) {
  readonly code = "ai_key_invalid" as const
}

/** The model's quota is spent for now. */
export class AiQuotaError extends Schema.TaggedError<AiQuotaError>()("AiQuotaError", fields) {
  readonly code = "ai_quota" as const
}

/** The model answered with nothing usable. */
export class AiFailedError extends Schema.TaggedError<AiFailedError>()("AiFailedError", fields) {
  readonly code = "ai_failed" as const
}

/** A request refused unread: a malformed body, query or path. */
export class InvalidRequestError extends Schema.TaggedError<InvalidRequestError>()("InvalidRequestError", fields) {
  readonly code = "invalid_request" as const
}

/** A setting no field of the app's settings declares. */
export class UnknownSettingError extends Schema.TaggedError<UnknownSettingError>()("UnknownSettingError", fields) {
  readonly code = "unknown_setting" as const
}

/** `.env` could not be written. */
export class SettingsUnwritableError extends Schema.TaggedError<SettingsUnwritableError>()(
  "SettingsUnwritableError",
  fields,
) {
  readonly code = "settings_unwritable" as const
}

/** A kept read or answer could not be stored. */
export class CacheUnwritableError extends Schema.TaggedError<CacheUnwritableError>()("CacheUnwritableError", fields) {
  readonly code = "cache_unwritable" as const
}

/** The platform answered, but not with anything readable. */
export class PlatformError extends Schema.TaggedError<PlatformError>()("PlatformError", fields) {
  readonly code = "platform_error" as const
}

/** The platform (or the server behind this one) did not answer. Usually clears in a few minutes. */
export class PlatformUnavailableError extends Schema.TaggedError<PlatformUnavailableError>()(
  "PlatformUnavailableError",
  fields,
) {
  readonly code = "platform_unavailable" as const
}

/** Every condition a request can fail with. */
export type FrontOfficeError =
  | NotFoundError
  | UnknownCompetitionError
  | ChatExpiredError
  | UnsupportedError
  | TradingClosedError
  | SubjectGoneError
  | ItemDecisionError
  | NotConfiguredError
  | LoginRequiredError
  | SessionExpiredError
  | CaptureRequiredError
  | AccessNotApprovedError
  | AiUnavailableError
  | AiKeyInvalidError
  | AiQuotaError
  | AiFailedError
  | InvalidRequestError
  | UnknownSettingError
  | SettingsUnwritableError
  | CacheUnwritableError
  | PlatformError
  | PlatformUnavailableError
