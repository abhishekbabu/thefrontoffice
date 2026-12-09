/** The Season tab's reads: the season played, read for luck and lineups, and the playoff race this week. */
import { Query } from "@effect/ui";
import { ApiError, api } from "@/lib/api";
import { wire } from "@/lib/wire";
import { tags, fields, FRESH, fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";

/** Your record against your all-play one, every team's luck, and your lineups against the best ones. */
export class GetLuck extends Query.Service<GetLuck>()("api/Luck", {
  args: fields.league,
  success: wire<Answer<LeagueApi["luck"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) =>
    fetching(() => api.league(competition, id).luck()),
  );
}

/** Every team's playoff race this week, with the season's chances; null once the regular season is over. */
export class GetRace extends Query.Service<GetRace>()("api/Race", {
  args: fields.league,
  success: wire<Answer<LeagueApi["race"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) =>
    fetching(() => api.league(competition, id).race()),
  );
}
