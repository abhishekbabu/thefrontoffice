import { Duration, Effect, Option, Result } from "effect"
import { HttpClient } from "effect/http"
import type { CacheNotOwnedError, CacheUnwritableError, DiskCache } from "./DiskCache"
import { outage, RetryPolicy, retrying } from "./Retry"

/**
 * Cached, retried access to a public JSON API, and the parallel cached fetch
 * every platform shares: `platforms/http.py`.
 *
 * Sleeper, ESPN and the Fantasy Premier League game are open and read-only:
 * plain GETs whose only obligations are politeness about volume and a second
 * attempt when a connection stalls. That is all they share, so it is a
 * collaborator a client holds, not a base it extends. Each client names its
 * own errors, so a failure surfaces as the one that platform already raises.
 */

export const DEFAULT_TIMEOUT = Duration.seconds(30)

/**
 * Enough to collapse a season of weekly requests into one wait, well inside
 * what these platforms ask: Sleeper documents 1000 a minute.
 */
export const MAX_PARALLEL_REQUESTS = 8

/** What a parallel fetch found: every value it has, and why each missing one is missing. */
export interface Batch<K, V, E> {
  readonly values: ReadonlyMap<K, V>
  readonly failures: ReadonlyMap<K, E>
}

/** The value under `key`, failing with why it would not load where it did not; a key never asked for is a defect. */
export const value = <K, V, E>(batch: Batch<K, V, E>, key: K): Effect.Effect<V, E> => {
  const failure = batch.failures.get(key)
  if (failure !== undefined) return Effect.fail(failure)
  return batch.values.has(key) ? Effect.succeed(batch.values.get(key) as V) : Effect.die(new Error(`Nothing was fetched under ${String(key)}`))
}

/** The same batch under the caller's own keys: a week number rather than a cache key. */
export const rekeyed = <N, K, V, E>(batch: Batch<K, V, E>, keys: ReadonlyMap<N, K>): Batch<N, V, E> => {
  const values = new Map<N, V>()
  const failures = new Map<N, E>()
  for (const [mine, theirs] of keys) {
    if (batch.values.has(theirs)) values.set(mine, batch.values.get(theirs) as V)
    const failure = batch.failures.get(theirs)
    if (failure !== undefined) failures.set(mine, failure)
  }
  return { values, failures }
}

/** One TTL for every key, or each key's own: a season's scoreboards, of which only the current week moves. */
export type Ttl = Duration.Duration | Readonly<Record<string, Duration.Duration>>

const ttlOf = (ttl: Ttl, key: string): Duration.Duration =>
  Duration.isDuration(ttl) ? ttl : (ttl[key] ?? Duration.zero)

/**
 * Each key's cached value, fetching only the misses, eight at a time. A
 * fetch that fails with an expected error is reported in `failures` rather
 * than failing the batch, so the caller decides whether a hole is tolerable;
 * a defect is a bug and fails it.
 */
export const fetchMany = <E, R>(
  cache: DiskCache,
  fetches: Readonly<Record<string, Effect.Effect<unknown, E, R>>>,
  ttl: Ttl,
): Effect.Effect<Batch<string, unknown, E>, never, R> =>
  Effect.forEach(
    Object.entries(fetches),
    ([key, fetch]) => Effect.map(Effect.result(cache.cached(key, ttlOf(ttl, key), fetch)), (result) => [key, result] as const),
    { concurrency: MAX_PARALLEL_REQUESTS },
  ).pipe(
    Effect.map((results) => {
      const values = new Map<string, unknown>()
      const failures = new Map<string, E>()
      for (const [key, result] of results) {
        if (Result.isSuccess(result)) values.set(key, result.success)
        else failures.set(key, result.failure)
      }
      return { values, failures }
    }),
  )

/** GETs against one public JSON API, retried and cached on disk. */
export interface JsonApiClient<E> {
  /** One GET, retried on transient failures, failing with the platform's error otherwise. */
  readonly get: (url: string, timeout?: Duration.Duration) => Effect.Effect<unknown, E>
  /**
   * The cached value for `key`, fetched and stored when stale or absent.
   * `keep` trims a response before it is stored, for an endpoint that answers
   * megabytes of which a handful of fields are read.
   */
  readonly cached: (
    key: string,
    url: string,
    ttl: Duration.Duration,
    options?: { readonly timeout?: Duration.Duration; readonly keep?: (raw: unknown) => unknown },
  ) => Effect.Effect<unknown, E>
  /** Several cached GETs at once, fetching only the misses, in parallel; a failed one is in `failures`, logged here. */
  readonly cachedMany: (
    urls: Readonly<Record<string, string>>,
    ttl: Ttl,
    keep?: (raw: unknown) => unknown,
  ) => Effect.Effect<Batch<string, unknown, E>>
  /** Drop each cached response whose key `match`es, so the next read fetches it; how many went. */
  readonly forget: (match: (key: string) => boolean) => Effect.Effect<number, CacheNotOwnedError | CacheUnwritableError>
}

/**
 * A client for the platform `name`, over `cache`.
 *
 * `error` is the platform's error for a failed request; `unavailable` the
 * one raised instead when the platform itself is down — a 5xx, a timeout, a
 * connection that never opened — so the message can say "try again later".
 */
export const make = <E>(options: {
  readonly name: string
  readonly cache: DiskCache
  readonly error: (detail: string) => E
  readonly unavailable: (outage: string) => E
  readonly timeout?: Duration.Duration
}): Effect.Effect<JsonApiClient<E>, never, HttpClient.HttpClient> =>
  Effect.gen(function* () {
    const http = HttpClient.filterStatusOk(yield* HttpClient.HttpClient)
    const retry = retrying(yield* RetryPolicy)
    const { name, cache } = options

    const get = (url: string, timeout: Duration.Duration = options.timeout ?? DEFAULT_TIMEOUT) =>
      retry(Effect.timeout(Effect.flatMap(http.get(url), (response) => response.json), timeout)).pipe(
        Effect.tapError((error) => Effect.logError(`${name} request failed (${url})`, error)),
        Effect.mapError((error) =>
          Option.match(outage(error), {
            onNone: () => options.error(`${name} request failed: ${error.message}`),
            onSome: options.unavailable,
          }),
        ),
        Effect.withSpan(`${name}.get`, { attributes: { "url.full": url } }),
      )

    const trimmed = (url: string, keep?: (raw: unknown) => unknown, timeout?: Duration.Duration) =>
      Effect.map(get(url, timeout), (raw) => (keep === undefined ? raw : keep(raw)))

    const cached: JsonApiClient<E>["cached"] = (key, url, ttl, { timeout, keep } = {}) =>
      cache.cached(key, ttl, trimmed(url, keep, timeout))

    const cachedMany: JsonApiClient<E>["cachedMany"] = (urls, ttl, keep) =>
      fetchMany(
        cache,
        Object.fromEntries(Object.entries(urls).map(([key, url]) => [key, trimmed(url, keep)])),
        ttl,
      ).pipe(
        Effect.tap((batch) =>
          Effect.forEach(batch.failures, ([key, error]) => Effect.logWarning(`${name} batch missing ${key}`, error), { discard: true }),
        ),
      )

    return { get, cached, cachedMany, forget: cache.forget } satisfies JsonApiClient<E>
  })
