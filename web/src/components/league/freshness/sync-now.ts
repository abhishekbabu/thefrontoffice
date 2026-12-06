/**
 * The freshness banner's "Sync now" where the server can fetch what is stale
 * itself: it starts the platform's sync for the league, watches it run, and
 * asks every answer about the league again once it is done, the banner's own
 * included.
 */
import { Command, Component, Query, UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Effect, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { IconButton } from "@/components/ui/controls/icon-button";
import createClient from "openapi-fetch";
import { ApiError, failure } from "@/lib/api";
import { ListLeagues } from "@/lib/queries/app";
import { fetching, tags, type Answer } from "@/lib/queries/cache";
import type { paths } from "@/lib/schema";
import type { ErrorBody } from "@/lib/types";
import { wire } from "@/lib/wire";

/**
 * The platform sync's two calls, kept beside the one control that makes them rather than in `api`: the banner loads
 * after the first paint, and so do these. Their own client for the same reason; `fetch` is looked up on each call,
 * so a test's interceptor reaches it.
 */
const client = createClient<paths>({ fetch: (request) => globalThis.fetch(request) });

/** Whether a failure's body is the server's own, which says what went wrong in words. */
function isErrorBody(body: unknown): body is ErrorBody {
  return typeof body === "object" && body !== null && "detail" in body && "code" in body;
}

/** The answer a call came back with, or the failure it carried, thrown. */
async function settle<T>(pending: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  const { data, error, response } = await pending;

  if (!response.ok || data === undefined) throw failure(isErrorBody(error) ? error : null, `${response.status} ${response.statusText}`);

  return data;
}

const sync = {
  /** Fetch again what a platform holds stale, of one league or every one where `league` is empty; answers at once. */
  start: (platform: string, league: string) =>
    settle(client.POST("/api/platforms/{platform}/sync", { params: { path: { platform }, query: { league } } })),
  /** How the last sync asked of a platform went: running, done, or failed and why. */
  run: (platform: string) => settle(client.GET("/api/platforms/{platform}/sync", { params: { path: { platform } } })),
};

/**
 * How the last sync asked of a platform went. Asked again every second while it runs, since fetching what is stale
 * is a round of platform reads, not one request. Provided here rather than with every query: only this asks it, and
 * it loads with the banner rather than with the first paint.
 */
export class GetSyncRun extends Query.Service<GetSyncRun>()("api/SyncRun", {
  args: { platform: Schema.String },
  success: wire<Answer<typeof sync.run>>(),
  error: ApiError,
  staleTime: 0,
  refetchInterval: (result) => (result._tag === "Success" && result.value.status === "running" ? "1 second" : undefined),
}) {
  static readonly layer = this.toLayer(({ platform }) => fetching(() => sync.run(platform)));
}

const SyncNowMessage = UiSchema.TaggedEnum({
  ClickedSync: {},
  StartedSync: {},
  FailedStartSync: { message: Schema.String },
  /** What the run query holds now: its status, or null while it has none. */
  ChangedRun: { status: Schema.NullOr(Schema.String) },
});

/** Starts the platform's sync of one league; it runs on the server, which reports progress separately. */
class StartSync extends Command.Service<StartSync>()("freshness/StartSync", {
  args: { platform: Schema.String, league: Schema.String },
  success: SyncNowMessage,
  invalidates: () => [GetSyncRun],
}) {
  static readonly layer = this.toLayer(({ platform, league }) =>
    fetching(() => sync.start(platform, league)).pipe(
      Effect.match({
        onSuccess: () => SyncNowMessage.StartedSync(),
        onFailure: (error: ApiError) => SyncNowMessage.FailedStartSync({ message: error.message }),
      }),
    ),
  );
}

/** Every answer about the league asked again, and the league list, which carries the week: what the sync refreshed. */
class AskLeagueAgain extends Command.Service<AskLeagueAgain>()("freshness/AskLeagueAgain", {
  invalidates: () => [tags.league, ListLeagues],
}) {
  static readonly layer = this.toLayer(() => Effect.void);
}

const SyncNowNoDeps = Html.component({
  name: "SyncNow",
  props: Schema.Struct({ platform: Schema.String, league: Schema.String }),
  model: Schema.Struct({ watching: Schema.Boolean, failed: Schema.NullOr(Schema.String) }),
  message: SyncNowMessage,
  queries: {
    run: {
      query: GetSyncRun,
      args: ({ props, model }) => (model.watching ? { platform: props.platform } : undefined),
      onChange: (result) => SyncNowMessage.ChangedRun({ status: AsyncResult.isSuccess(result) ? result.value.status : null }),
    },
  },
  restore: false,
}).make({
  init: () => ({ watching: false, failed: null }),
  update: {
    ClickedSync: ($) => $.evolve({ failed: null }).run(StartSync.make({ platform: $.props.platform, league: $.props.league })),
    StartedSync: ($) => $.evolve({ watching: true }),
    FailedStartSync: ($, { message }) => $.evolve({ failed: message }),
    // Polling stops on its own once the run is no longer running.
    ChangedRun: ($, { status }) => (status === "done" ? $.evolve({ watching: false }).run(AskLeagueAgain.make({})) : $.model),
  },
  view: (h, model) => {
    const run = AsyncResult.isSuccess(h.queries.run) ? h.queries.run.value : null;
    const running = h.isRunning(StartSync) || (model.watching && run?.status === "running");
    const failed = model.failed ?? (model.watching && run?.status === "failed" ? run.detail : null);

    return IconButton(h, {
      key: "sync-now",
      props: {
        label: running ? "Syncing…" : failed === null ? "Sync now" : `Sync failed: ${failed}`,
        icon: "rotate-cw",
        iconClass: running ? "motion-safe:animate-spin" : undefined,
        disabled: running,
      },
      onEmit: { Clicked: () => SyncNowMessage.ClickedSync() },
    });
  },
});

/** Fetches what the platform holds stale for one league now, and asks the league again once it is done. */
export const SyncNow = SyncNowNoDeps.pipe(Component.provide([StartSync.layer, AskLeagueAgain.layer, GetSyncRun.layer]));
