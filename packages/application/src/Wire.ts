import { type Failure, type Order, type PlayerPage, type Provider } from "@fo/domain"
import { Effect, Option } from "effect"

/**
 * One page of free agents, with what is left of the moves to add one by:
 * the part of `WeekEngine.wire` (`application/week.py`) a competition needs
 * where its forecast prices no pickup and its waivers keep no claim window.
 * A page ranked by your needs, or priced by the week's simulation, is the
 * week engine's, which the Python app still runs.
 */
export const page = (provider: Provider, leagueId: string, query: Order.PlayerQuery): Effect.Effect<PlayerPage, Failure> =>
  Effect.gen(function* () {
    const found = yield* provider.core.freeAgents(leagueId, query)
    const budget = yield* Option.match(provider.ports.MoveBudgetProvider, {
      onNone: () => Effect.succeed([]),
      onSome: (port) =>
        port.moveBudget(leagueId).pipe(
          Effect.catch((error) => Effect.as(Effect.logWarning(`Showing the week without the moves left: ${error.detail}`), [])),
        ),
    })
    return { ...found, budget: [...budget] }
  })

/** Whether `page` answers `query` for `provider`: neither ranked by needs nor priced by a simulation. */
export const answers = (provider: Provider, query: Order.PlayerQuery): boolean =>
  query.sort !== NEEDS_SORT && !provider.pricesPickups

/** The order a wire is asked for by your needs: the to-do list's adds first. */
export const NEEDS_SORT = "needs"
