/** Whose share of the game is moving: a league's usage trends. */
import { Query } from "@effect/ui";
import { ApiError, api } from "@/lib/api";
import { wire } from "@/lib/wire";
import { tags, fields, FRESH, fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";

/** Your players' trends, and the rising roles on the wire and the league's other rosters. */
export class GetUsageTrends extends Query.Service<GetUsageTrends>()("api/UsageTrends", {
  args: fields.league,
  success: wire<Answer<LeagueApi["trends"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) =>
    fetching(() => api.league(competition, id).trends()),
  );
}
