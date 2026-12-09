import { CurrentLeague, LeagueScope, OpenLeague, Refusals, Requires, RequiresAI } from "@fo/api"
import { InvalidRequestError } from "@fo/domain"
import { Effect, Layer, SchemaIssue } from "effect"
import { HttpRouter } from "effect/http"
import { HttpApiMiddleware } from "effect/http-api"

/**
 * The league a request names, read off its path before anything is decoded.
 * The Python app still resolves the entry (and answers `unknown_competition`)
 * behind each translated route, so this resolves nothing yet; a ported route
 * looks its entry up in the registry here.
 */
export const LeagueScopeLive = Layer.succeed(LeagueScope, (effect) =>
  Effect.flatMap(HttpRouter.RouteContext, ({ params }) => {
    const competition = params["competition"] ?? ""
    const platform = params["platform"] ?? ""
    return Effect.provideService(effect, CurrentLeague, {
      competition,
      platform,
      key: `${competition}-${platform}`,
      leagueId: params["league_id"] ?? "",
    })
  }),
)

// Opening the league, the capability and the model are the Python app's
// checks while it answers: it raises their conditions, and the relay reads
// them back as these middlewares declare them. A ported route checks here.
export const OpenLeagueLive = Layer.succeed(OpenLeague, (effect) => effect)
export const RequiresLive = Layer.succeed(Requires, (effect) => effect)
export const RequiresAILive = Layer.succeed(RequiresAI, (effect) => effect)

/** A path, query or body that does not decode: `invalid_request` (422), saying what was wrong. */
export const RefusalsLive = HttpApiMiddleware.layerSchemaErrorTransform(Refusals, (error) =>
  Effect.fail(
    new InvalidRequestError({
      detail: `The request's ${error.kind.toLowerCase()} is not valid: ${SchemaIssue.makeFormatterDefault()(error.cause.issue)}`,
    }),
  ),
)

export const MiddlewareLive = Layer.mergeAll(
  LeagueScopeLive,
  OpenLeagueLive,
  RequiresLive,
  RequiresAILive,
  RefusalsLive,
)
