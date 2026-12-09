import type { DiskCache } from "@fo/platforms"
import { type Duration, Effect, Option, Schema } from "effect"
import * as Scopes from "./Scopes"

/**
 * One value the app keeps for itself, a scope at a time, over a disk cache:
 * what every store in `adapters/outbound/storage/` does, read back through a
 * `Schema`. Each store is a thin instance naming its schema, how long it
 * keeps, and whether a scope may still be filed under a competition's former name.
 *
 * What is kept decodes from exactly what the Python app wrote — its
 * `model_dump(mode="json")`, or the plain dicts its logs keep — and is
 * written back in the same shape, so either server reads the other's.
 */

/** What is kept under a scope no longer reads as what the store keeps. */
export class KeptUnreadableError extends Schema.TaggedError<KeptUnreadableError>()("KeptUnreadableError", {
  scope: Schema.String,
  reason: Schema.String,
}) {
  get code() {
    return "error" as const
  }

  get detail(): string {
    return `What is kept under ${this.scope} no longer reads: ${this.reason}`
  }
}

export interface KeptStore<A> {
  /** What is kept under `scope` within the store's time; nothing where nothing is. */
  readonly read: (scope: string) => Effect.Effect<Option.Option<A>, KeptUnreadableError>
  /** Keep `value` under `scope`, replacing what was. Refused where the Python app writes that scope. */
  readonly write: (scope: string, value: A) => Effect.Effect<void, DiskCache.CacheNotOwnedError>
}

export interface Options<A, I> {
  readonly schema: Schema.Codec<A, I>
  /** How long a value is read back after it was last written. */
  readonly keepFor: Duration.Duration
  /** Whether a scope with nothing under it is looked for under its competition's former name. */
  readonly formerNames?: boolean
}

export const make = <A, I>(cache: DiskCache.DiskCache, options: Options<A, I>): KeptStore<A> => {
  const decode = Schema.decodeUnknownEffect(options.schema)
  const encode = Schema.encodeEffect(options.schema)
  const stored = (scope: string) =>
    options.formerNames === true
      ? Scopes.read(cache, scope, options.keepFor)
      : Effect.map(cache.lookup(scope, options.keepFor), Option.map((hit) => hit.value))

  return {
    read: (scope) =>
      Effect.flatMap(stored(scope), (found) =>
        Option.isNone(found)
          ? Effect.succeedNone
          : decode(found.value).pipe(
              Effect.map(Option.some),
              Effect.mapError((error) => new KeptUnreadableError({ scope, reason: error.message })),
              Effect.tapError((error) => Effect.logWarning(error.detail)),
            ),
      ),
    // A value of the store's own type always encodes; one that does not is a bug.
    write: (scope, value) => Effect.flatMap(Effect.orDie(encode(value)), (encoded) => cache.set(scope, encoded)),
  }
}

/** `read`, with what no longer reads taken as nothing kept: what the stores that swallow a `ValidationError` do. */
export const readOrNothing = <A>(store: KeptStore<A>, scope: string): Effect.Effect<Option.Option<A>> =>
  store.read(scope).pipe(Effect.orElseSucceed(() => Option.none<A>()))
