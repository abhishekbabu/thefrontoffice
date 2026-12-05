/** The moves you planned for a later day: what the Rosters page lists and the calendar adds to. */
import { Query } from "@effect/ui";
import { ApiError, api } from "@/lib/api";
import { wire } from "@/lib/wire";
import { tags, fields, FRESH, fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";

/** The moves you planned for a later day, soonest first. */
export class GetPlans extends Query.Service<GetPlans>()("api/Plans", {
  args: fields.league,
  success: wire<Answer<LeagueApi["plans"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) => fetching(() => api.league(competition, id).plans()));
}
