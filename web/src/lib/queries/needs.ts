/** What each team in a league is short of, has to spare, and has coming back with no room for. */
import { Query } from "@effect/ui";
import { ApiError, api } from "@/lib/api";
import { wire } from "@/lib/wire";
import { tags, fields, FRESH, fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";

/** Every team's needs, yours first. */
export class GetTeamNeeds extends Query.Service<GetTeamNeeds>()("api/TeamNeeds", {
  args: fields.league,
  success: wire<Answer<LeagueApi["needs"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) =>
    fetching(() => api.league(competition, id).needs()),
  );
}
