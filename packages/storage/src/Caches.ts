import { DiskCache } from "@fo/platforms"
import { Config, Context } from "effect"

/**
 * The two caches the app keeps for itself rather than a platform's answers:
 * `ANSWER_CACHE_DIR` holds the model's kept answers, `ITEM_STATE_DIR` the
 * manager's decisions and the app's own records (moves, plans, forecasts, the
 * day logs). Their names are what `FO_TS_WRITES` calls them.
 */

/** Every kept model answer: `.answer_cache` by default. */
export class AnswerCache extends Context.Service<AnswerCache, DiskCache.DiskCache>()("@fo/storage/AnswerCache") {
  static readonly layer = (open: DiskCache.Open) =>
    DiskCache.layer(AnswerCache, {
      name: "answers",
      directory: Config.String("ANSWER_CACHE_DIR").pipe(Config.withDefault(".answer_cache")),
      open,
    })
}

/** The manager's decisions and the app's own records: `.item_state` by default. */
export class ItemStateCache extends Context.Service<ItemStateCache, DiskCache.DiskCache>()("@fo/storage/ItemStateCache") {
  static readonly layer = (open: DiskCache.Open) =>
    DiskCache.layer(ItemStateCache, {
      name: "items",
      directory: Config.String("ITEM_STATE_DIR").pipe(Config.withDefault(".item_state")),
      open,
    })
}
