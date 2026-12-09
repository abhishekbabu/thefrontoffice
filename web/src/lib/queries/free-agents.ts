/** The free agents, and the calls made on them. */
import { Query } from "@effect/ui";
import { Schema } from "effect";
import { ApiError, api } from "@/lib/api";
import type { FreeAgentQuery } from "@/lib/types";
import { wire } from "@/lib/wire";
import { tags, fields, FRESH, fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";

/** A page of the free agents, filtered and ordered as asked. */
export class GetFreeAgents extends Query.Service<GetFreeAgents>()("api/FreeAgents", {
  args: {
    ...fields.league,
    ...fields.order,
    offset: Schema.Number,
    search: Schema.String,
    position: Schema.String,
    /** One club's players alone; empty keeps every club. */
    club: Schema.String,
    view: Schema.String,
    /** "streamer" or "keeper" to keep only those; empty keeps both. */
    pickup: Schema.String,
    /** The players to keep, by id; empty keeps everyone. */
    ids: Schema.Array(Schema.String),
  },
  success: wire<Answer<LeagueApi["freeAgents"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id, sort, descending, pickup, ids, ...asked }) =>
    fetching(() => api.league(competition, id).freeAgents({ ...asked, sort, descending, ...filters(pickup, ids) })),
  );
}

/** The filters a page of the wire is asked with beside its order and window. */
type Filters = { -readonly [K in "pickup" | "ids"]?: FreeAgentQuery[K] };

/** The add type and the players to keep, as the server takes them: each left out where it keeps everyone. */
function filters(pickup: string, ids: readonly string[]): Filters {
  const kept: Filters = {};

  if (pickup === "streamer" || pickup === "keeper") kept.pickup = pickup;

  if (ids.length > 0) kept.ids = [...ids];

  return kept;
}

/** The calls already made on these free agents, without asking the model. */
export class GetFreeAgentCalls extends Query.Service<GetFreeAgentCalls>()("api/FreeAgentCalls", {
  args: { ...fields.league, ids: Schema.Array(Schema.String) },
  success: wire<Answer<LeagueApi["freeAgentCalls"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id, ids }) =>
    fetching(() => api.league(competition, id).freeAgentCalls([...ids])),
  );
}
