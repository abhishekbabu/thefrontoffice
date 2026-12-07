/** How each manager in a league plays, from the season's moves, and what its blind bids have taken to win. */
import { Query } from "@effect/ui";
import { ApiError, api } from "@/lib/api";
import { wire } from "@/lib/wire";
import { tags, fields, FRESH, fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";

/** Every manager's profile, most trades first, and the league's winning bids by position. */
export class GetManagers extends Query.Service<GetManagers>()("api/Managers", {
  args: fields.league,
  success: wire<Answer<LeagueApi["managers"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) =>
    fetching(() => api.league(competition, id).managers()),
  );
}
