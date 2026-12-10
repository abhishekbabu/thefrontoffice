import type { Stores } from "@fo/domain"
import { AnswerCache, Engines, ItemStateCache } from "@fo/storage"
import { Context, Effect, Layer } from "effect"

/**
 * The app's own records the engines read and keep, over the items and the
 * answers caches: `bootstrap.py`'s stores. Each write is refused unless
 * `FO_TS_WRITES` (or the port matrix) hands this server its scope, so the
 * Python app stays the one writer of what it still writes.
 */
export class Kept extends Context.Service<Kept, Stores.Stores>()("@fo/server/Kept") {
  static readonly layer = Layer.effect(
    Kept,
    Effect.gen(function* () {
      return Engines.stores(yield* ItemStateCache, yield* AnswerCache)
    }),
  )
}
