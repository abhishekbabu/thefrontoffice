import { TeamRef } from "@fo/domain"
import { Schema } from "effect"
import { HttpApi, HttpApiEndpoint, HttpApiGroup } from "effect/http-api"

/** What `/api/health` answers as soon as the server serves, reading no platform. */
export const Health = Schema.Struct({ status: Schema.Literal("ok") })

export class HealthGroup extends HttpApiGroup.make("health", { topLevel: true }).add(
  HttpApiEndpoint.get("health", "/api/health", { success: Health }),
) {}

/** Where everything about one league lives: `LEAGUE` in `routes/deps.py`. */
const LEAGUE = "/api/competitions/:key/leagues/:league_id"

const League = { key: Schema.String, league_id: Schema.String }

/** Everyone else in the league. */
export class TeamsGroup extends HttpApiGroup.make("teams").add(
  HttpApiEndpoint.get("teams", `${LEAGUE}/teams`, { params: League, success: Schema.Array(TeamRef) }),
) {}

/**
 * The contract the TypeScript server owns. Every route it does not list yet is
 * served by the Python app behind the gateway's proxy.
 */
export class Api extends HttpApi.make("front-office").add(HealthGroup).add(TeamsGroup) {}
