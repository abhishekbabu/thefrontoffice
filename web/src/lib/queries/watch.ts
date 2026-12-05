/** The free agents you are watching, which the to-do list reads for a role opening. */
import { Query } from "@effect/ui";
import { ApiError, api } from "@/lib/api";
import { wire } from "@/lib/wire";
import { tags, fields, FRESH, fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";

/** The free agents you starred to watch for a role opening. */
export class GetWatchlist extends Query.Service<GetWatchlist>()("api/Watchlist", {
  args: fields.league,
  success: wire<Answer<LeagueApi["watchlist"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) => fetching(() => api.league(competition, id).watchlist()));
}
