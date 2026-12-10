import { CacheUnwritableError, type Stores } from "@fo/domain"
import { Effect, Option } from "effect"

/**
 * Every store in memory, each scope's value in one map, refusing every write
 * where `refuse`: as the Python app's stores look to a server that does not own them.
 */
export const memory = (initial: Readonly<Record<string, unknown>> = {}, refuse = false) => {
  const kept = new Map<string, unknown>(Object.entries(initial))
  const read = <A>(scope: string, none: A) => Effect.sync(() => (kept.has(scope) ? (kept.get(scope) as A) : none))
  const write = (scope: string, value: unknown) =>
    refuse ? Effect.fail(new CacheUnwritableError({ detail: `${scope} is not ours` })) : Effect.sync(() => void kept.set(scope, value))
  const list: Stores.PlayerListStore = { playerIds: (scope) => read(scope, []), save: write }
  const stores: Stores.Stores = {
    items: { states: (scope) => read(scope, {}), save: write },
    untouchables: list,
    watchlists: list,
    plans: { moves: (scope) => read(scope, []), save: write },
    moves: { moves: (scope) => read(scope, []), save: write },
    forecasts: {
      forecasts: (scope) => read(scope, []),
      scopes: Effect.succeed([...kept.keys()].filter((scope) => scope.startsWith("forecasts:"))),
      save: write,
    },
    judgments: { latest: (scope) => Effect.sync(() => Option.fromNullishOr(kept.get(scope) as Stores.Judged | undefined)), save: write },
    replays: { weeks: (scope) => read(scope, []), save: write },
    markets: { calls: (scope) => read(scope, []), save: write },
  }
  return { kept, stores }
}
