import { Cause, Context, DateTime, Duration, Effect, Option, Schedule } from "effect"
import { HttpClientError } from "effect/http"
import { parseHttpDate } from "./Timestamps"

/**
 * When a platform request is worth a second attempt, and when its failure
 * means the platform is down: `platforms/retry.py`.
 *
 * Every platform fails the same ways — the connection stalls, the server
 * answers 5xx, or it answers 429 to say "come back later" — so one
 * classification serves them all, and the outage a person is told about is
 * read off the same rules that decide a retry. Retrying a 404 or a changed
 * payload would only burn a rate limit on a request that fails identically.
 */

/** How Sleeper, FPL, ESPN and Yahoo's API all say "too many requests". */
export const RATE_LIMITED = 429

/** How Yahoo's frontend hosts say it instead: a status outside HTTP's range. */
export const DENIED = 999

/**
 * What says the platform itself is not answering, in a few words; nothing for
 * any other failure. A 5xx is the server saying it cannot answer, a 429 or
 * 999 refusing to for now, a timeout or a dropped connection not answering at
 * all. Any other 4xx is a request understood and turned down.
 */
export const outage = (error: unknown): Option.Option<string> => {
  if (Cause.isTimeoutError(error)) return Option.some("it timed out")
  if (!HttpClientError.isHttpClientError(error)) return Option.none()
  switch (error.reason._tag) {
    case "StatusCodeError": {
      const status = error.reason.response.status
      return status >= 500 || status === RATE_LIMITED || status === DENIED ? Option.some(`it answered ${status}`) : Option.none()
    }
    case "TransportError":
      return Option.some("the connection failed")
    default:
      return Option.none()
  }
}

/** Whether a failure is worth a second attempt. */
export const isTransient = (error: unknown): boolean => Option.isSome(outage(error))

/**
 * How long a refusal asked to be left alone, from its `Retry-After`: a number
 * of seconds or an HTTP date. A date already past asks for nothing; an
 * unreadable header is read as absent.
 */
export const retryAfter = (error: unknown, now: DateTime.Utc): Option.Option<Duration.Duration> => {
  const response = HttpClientError.isHttpClientError(error) ? error.response : undefined
  const value = (response?.headers["retry-after"] ?? "").trim()
  if (value === "") return Option.none()
  if (/^\d+$/.test(value)) return Option.some(Duration.seconds(Number(value)))
  return Option.map(parseHttpDate(value), (when) =>
    DateTime.isLessThanOrEqualTo(when, now) ? Duration.zero : DateTime.distance(now, when),
  )
}

/**
 * How many times to try a transient failure, backing off exponentially
 * between attempts: tenacity's `wait_exponential(multiplier, min, max)`, so
 * 2s then 4s by default. Handed to each client through the context, so a
 * test hands it `NO_WAIT`, which keeps the attempts and drops the waiting.
 */
export interface RetryPolicy {
  readonly attempts: number
  readonly minWait: Duration.Duration
  readonly maxWait: Duration.Duration
  readonly multiplier: Duration.Duration
  /** Whether a wait is sat out at all: off for a test, which counts attempts, not seconds. */
  readonly waits: boolean
}

export const DEFAULT: RetryPolicy = {
  attempts: 3,
  minWait: Duration.seconds(2),
  maxWait: Duration.seconds(20),
  multiplier: Duration.seconds(2),
  waits: true,
}

export const NO_WAIT: RetryPolicy = { ...DEFAULT, waits: false }

export const RetryPolicy = Context.Reference<RetryPolicy>("@fo/platforms/RetryPolicy", { defaultValue: () => DEFAULT })

/**
 * Whether `error` is transient and asked for no longer a wait than `policy`
 * would ever sit out. A server naming a `Retry-After` past `maxWait` is not
 * retried: asking sooner than it said is the hammering the header is there to
 * stop, and the caller hears of the refusal at once instead.
 */
export const worthRetrying = (policy: RetryPolicy) => (error: unknown) =>
  Effect.map(DateTime.now, (now) =>
    isTransient(error) &&
    Option.match(retryAfter(error, now), { onNone: () => true, onSome: (wait) => Duration.isLessThanOrEqualTo(wait, policy.maxWait) }),
  )

/** The waits between attempts: the backoff, clamped, or the `Retry-After` the refusal named where that is longer. */
export const schedule = (policy: RetryPolicy): Schedule.Schedule<Duration.Duration, unknown> =>
  Schedule.exponential(policy.multiplier, 2).pipe(
    Schedule.modifyDelay(({ duration, input }) =>
      Effect.map(DateTime.now, (now) => {
        const backoff = Duration.clamp(duration, { minimum: policy.minWait, maximum: policy.maxWait })
        return Option.match(retryAfter(input, now), { onNone: () => backoff, onSome: (asked) => Duration.max(backoff, asked) })
      }),
    ),
  )

/** `effect` tried up to `attempts` times in all, at once: what `NO_WAIT` asks, since even a zero-length sleep waits on a test clock. */
const tryAgainAtOnce = <A, E, R>(effect: Effect.Effect<A, E, R>, policy: RetryPolicy, attempts: number): Effect.Effect<A, E, R> =>
  Effect.catch(effect, (error) =>
    Effect.flatMap(worthRetrying(policy)(error), (worth) =>
      worth && attempts > 1 ? tryAgainAtOnce(effect, policy, attempts - 1) : Effect.fail(error),
    ),
  )

/**
 * `effect`, retried under `policy` while it fails transiently. The original
 * error comes back once the attempts run out, so the caller can translate it
 * into its own platform's error. A client reads the policy when it is built
 * (`RetryPolicy`), as Python's are handed theirs.
 */
export const retrying =
  (policy: RetryPolicy) =>
  <A, E, R>(effect: Effect.Effect<A, E, R>): Effect.Effect<A, E, R> => {
    const logged = Effect.tapError(effect, (error) =>
      Option.match(outage(error), { onNone: () => Effect.void, onSome: (why) => Effect.logDebug(`Request failed: ${why}`) }),
    )
    return policy.waits
      ? Effect.retry(logged, { schedule: schedule(policy), while: worthRetrying(policy), times: policy.attempts - 1 })
      : tryAgainAtOnce(logged, policy, policy.attempts)
  }
