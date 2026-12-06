/** How current a league's pages are: the banner above every one. */
import { Query } from "@effect/ui";
import { Schema } from "effect";
import { ApiError, api } from "@/lib/api";
import { wire } from "@/lib/wire";
import { tags, fields, FRESH, fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";

/** What a league's freshness answers: the server's own `Freshness`. */
export type Freshness = Answer<LeagueApi["freshness"]>;

/**
 * How current one league's pages are, for the banner above them. Asked again each minute, so its age moves
 * and a sync made in another tab shows; a refresh or a renewal asks at once.
 */
export class GetFreshness extends Query.Service<GetFreshness>()("api/Freshness", {
  args: fields.league,
  success: wire<Freshness>(),
  error: ApiError,
  staleTime: FRESH,
  refetchInterval: () => "1 minute",
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league }) => fetching(() => api.league(competition, league).freshness()));
}

/**
 * How the last sync asked of a platform went. Asked again every second while it runs, since fetching what is stale
 * is a round of platform reads, not one request.
 */
export class GetSyncRun extends Query.Service<GetSyncRun>()("api/SyncRun", {
  args: { platform: Schema.String },
  success: wire<Answer<typeof api.syncRun>>(),
  error: ApiError,
  staleTime: 0,
  refetchInterval: (result) => (result._tag === "Success" && result.value.status === "running" ? "1 second" : undefined),
}) {
  static readonly layer = this.toLayer(({ platform }) => fetching(() => api.syncRun(platform)));
}
