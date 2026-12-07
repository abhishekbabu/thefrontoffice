/** A category league's build and the season behind it: what the Season tab shows, and what Players and Trades apply. */
import { Query } from "@effect/ui";
import { ApiError, api } from "@/lib/api";
import { wire } from "@/lib/wire";
import { tags, fields, FRESH, fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";

/** Every settled week against every category, with each category's record; empty in a points league. */
export class GetProfile extends Query.Service<GetProfile>()("api/Profile", {
  args: fields.league,
  success: wire<Answer<LeagueApi["profile"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) => fetching(() => api.league(competition, id).profile()));
}

/** The build chosen, the builds the roster fits best, and what the chosen one changes; empty in a points league. */
export class GetBuild extends Query.Service<GetBuild>()("api/Build", {
  args: fields.league,
  success: wire<Answer<LeagueApi["build"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) => fetching(() => api.league(competition, id).build()));
}

/** The trade the chosen build points to, asked apart from the plan: a trade search is seconds. */
export class GetBuildBuy extends Query.Service<GetBuildBuy>()("api/BuildBuy", {
  args: fields.league,
  success: wire<Answer<LeagueApi["buildBuy"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) =>
    fetching(() => api.league(competition, id).buildBuy()),
  );
}
