import { type Failure, type Order, type PlayerPage, type Provider } from "@fo/domain"
import { Effect, Option } from "effect"

/**
 * One page of free agents, with what is left of the moves to add one by:
 * the part of `WeekEngine.wire` (`application/week.py`) a competition needs
 * where its forecast prices no pickup and its waivers keep no claim window.
 * A page ranked by your needs is the week engine's (`Week.byNeeds`); one
 * priced by the week's simulation is the Python app's still.
 */
export const page = (provider: Provider, leagueId: string, query: Order.PlayerQuery): Effect.Effect<PlayerPage, Failure> =>
  Effect.flatMap(provider.core.freeAgents(leagueId, query), (found) => budgeted(provider, leagueId, found))

/** `found` with what is left of the moves to add one by; none where it will not load. */
export const budgeted = (provider: Provider, leagueId: string, found: PlayerPage): Effect.Effect<PlayerPage> =>
  Effect.gen(function* () {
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

/** Whether the week engine's page by your needs answers it here: nothing priced, and no team needs to fit to. */
export const answersByNeeds = (provider: Provider, query: Order.PlayerQuery): boolean =>
  query.sort === NEEDS_SORT && !provider.pricesPickups && !provider.elsewhere.has("TeamNeedsProvider")

/** The order a wire is asked for by your needs: the to-do list's adds first. */
export const NEEDS_SORT = "needs"
