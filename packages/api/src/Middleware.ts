import { Context } from "effect"
import { HttpApiMiddleware } from "effect/http-api"
import * as Errors from "./Errors"

/**
 * The league a request is about: the registry entry its `:competition` and
 * `:platform` name, and the league id where the path has one. `key` is the
 * entry's key everywhere outside the HTTP paths (`nba-yahoo`), which kept
 * answers and the Python app's v1 routes still use.
 */
export interface League {
  readonly competition: string
  readonly platform: string
  readonly key: string
  readonly leagueId: string
}

export class CurrentLeague extends Context.Service<CurrentLeague, League>()("@fo/api/CurrentLeague") {}

/**
 * Resolves the registry entry from the path, cheaply and with no credentials,
 * so a route that never reads the platform (a pin, a mark) never opens it. It
 * runs before the path, query or body is decoded, so an unknown competition is
 * a 404 before a malformed body is a 422, on every route alike.
 */
export class LeagueScope extends HttpApiMiddleware.Service<LeagueScope, { provides: CurrentLeague }>()(
  "@fo/api/LeagueScope",
  { error: Errors.UnknownCompetition },
) {}

/**
 * Opens the league on its platform: credentials, session and the platform
 * itself, whose failures every read behind it can answer with.
 */
export class OpenLeague extends HttpApiMiddleware.Service<OpenLeague>()("@fo/api/OpenLeague", {
  error: Errors.LeagueErrors,
}) {}

/**
 * A capability the competition may lack: a route behind it answers
 * `unsupported` (404) where the provider does not implement the port its
 * endpoint names (`Port`). The same ports flag `Competition`, so a flag and
 * its route cannot drift.
 */
export class Requires extends HttpApiMiddleware.Service<Requires>()("@fo/api/Requires", {
  error: Errors.Unsupported,
}) {}

/** The optional port (`domain/ports.py`) an endpoint behind `Requires` needs: `TradeMarketProvider`. */
export const Port = Context.Reference<string>("@fo/api/Port", { defaultValue: () => "" })

/** Routes that call the model: none is offered without a key. */
export class RequiresAI extends HttpApiMiddleware.Service<RequiresAI>()("@fo/api/RequiresAI", {
  error: Errors.AiUnavailable,
}) {}

/**
 * Every route: a path, query or body that does not decode is `invalid_request`
 * (422), the one shape the client reads for every failure.
 */
export class Refusals extends HttpApiMiddleware.Service<Refusals>()("@fo/api/Refusals", {
  error: Errors.InvalidRequest,
}) {}
