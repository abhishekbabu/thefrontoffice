/** The moves worth making over the periods ahead, in one league. */
import { Query } from "@effect/ui";
import { ApiError, api } from "@/lib/api";
import { wire } from "@/lib/wire";
import { tags, FRESH, fetching, fields, type Answer, type LeagueApi } from "@/lib/queries/cache";

/** The best schedule of moves and boosts over the periods ahead, making every move now, and the runners-up. */
export type MovePlan = Answer<LeagueApi["planner"]>;

/** One schedule of moves over the periods, and what it gains over making none. */
export type PlanOption = MovePlan["best"];

/** One period of a schedule: its moves, the allowance spent, the boost played, what it expects. */
export type PlanStep = PlanOption["steps"][number];

/** The best schedule of moves and boosts, making every move now, and the runners-up. */
export class GetPlanner extends Query.Service<GetPlanner>()("api/Planner", {
  args: fields.league,
  success: wire<Answer<LeagueApi["planner"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) =>
    fetching(() => api.league(competition, id).planner()),
  );
}
