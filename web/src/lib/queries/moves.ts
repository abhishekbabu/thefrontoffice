/** The moves the app suggested that the manager made, in one league. */
import { Query } from "@effect/ui";
import { ApiError, api } from "@/lib/api";
import { wire } from "@/lib/wire";
import { tags, FRESH, fetching, fields, type Answer, type LeagueApi } from "@/lib/queries/cache";

/** One move made: why it was suggested then, and how it has gone since. */
export type LoggedMove = Answer<LeagueApi["moves"]>[number];

/** Newest first; each with what its players scored since, where the competition can say. */
export class GetMoves extends Query.Service<GetMoves>()("api/Moves", {
  args: fields.league,
  success: wire<Answer<LeagueApi["moves"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) => fetching(() => api.league(competition, id).moves()));
}
