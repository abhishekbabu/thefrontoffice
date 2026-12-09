/**
 * The API client.
 *
 * Its types are not written here: they are the server's response models,
 * generated into `schema.ts` and named in `lib/types.ts`. A field added to
 * `ScoutReport` arrives with the next `just api-types`, and `just check-web`
 * fails until it has.
 *
 * Each call names its route by the schema's own path, through `openapi-fetch`,
 * so its parameters, body and answer are the route's: a path the server does
 * not serve, or a route changed to return something else, fails to compile
 * here instead of handing a component the wrong shape.
 */
import createClient from "openapi-fetch";
import { Schema } from "effect";
import type { components, paths } from "@/lib/schema";
import type { ErrorBody, ErrorCode, FreeAgentQuery, ItemDecision, PlayerOrder, Remedy, Subject } from "@/lib/types";
import { wire } from "@/lib/wire";

/**
 * A failure the server described in its own words, ready to show as-is.
 *
 * `code` names the condition and `remedy` what can be done about it, both the
 * server's to say: the page renders the remedy rather than deciding one. A
 * Schema, so a query that fails carries it as its error and a page reads the
 * remedy off the result.
 */
export class ApiError extends Schema.TaggedError<ApiError>()("ApiError", {
  message: Schema.String,
  code: wire<ErrorCode>(),
  remedy: Schema.NullOr(wire<Remedy>()),
}) {}

/** Whether `error` is the server saying it no longer holds a conversation: it restarted, or dropped it as the oldest. */
export function isExpired(error: Error | null): boolean {
  return error instanceof ApiError && error.code === "chat_expired";
}

function isErrorBody(body: unknown): body is ErrorBody {
  return typeof body === "object" && body !== null && "detail" in body && "code" in body;
}

/**
 * The failure a response carries.
 *
 * The server sends every failure as an `ErrorBody`. A response without one
 * never reached it — a proxy with the server down — and says so by its status.
 */
export function failure(body: ErrorBody | null, status: string): ApiError {
  const { detail, code, remedy } = body ?? { detail: `The server did not answer (${status}).`, code: "error", remedy: null };

  return new ApiError({ message: detail, code, remedy });
}

/**
 * Looked up on each call rather than captured once: a test's interceptor
 * replaces `fetch` after this module has loaded.
 */
const client = createClient<paths>({ fetch: (request) => globalThis.fetch(request) });

/** The answer a call came back with, or the failure it carried, thrown. */
async function settle<T>(pending: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  const { data, error, response } = await pending;

  if (!response.ok || data === undefined) throw failure(isErrorBody(error) ? error : null, `${response.status} ${response.statusText}`);

  return data;
}

/** A query's parameters, any of them left out or `undefined`. */
type Loose<Query> = { [K in keyof Query]?: Query[K] | undefined };

/** `query` without the values left empty, so the server applies its own default. */
function present<Query extends object>(query: Loose<Query>): Query {
  // SAFETY: only keys whose value is empty are dropped, and every such key is optional in a query.
  return Object.fromEntries(Object.entries(query).filter(([, value]) => value !== "" && value !== undefined)) as Query;
}

/**
 * Everything asked of one league, addressed by the same two path parameters.
 *
 * `openapi-fetch` encodes each parameter, so an id with a slash in it stays
 * one segment rather than addressing a different route.
 */
export function leagueApi(key: string, league: string) {
  const at = { key, league_id: league };

  return {
    roster: (order: Loose<PlayerOrder> = {}) =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/roster", { params: { path: at, query: present(order) } })),
    player: (id: string) =>
      settle(
        client.GET("/api/competitions/{key}/leagues/{league_id}/players/{player_id}", {
          params: { path: { ...at, player_id: id } },
        }),
      ),
    /** One tab of his drawer read only when opened (`PlayerDetail.deferred`). */
    playerTab: (id: string, tab: string) =>
      settle(
        client.GET("/api/competitions/{key}/leagues/{league_id}/players/{player_id}/tabs/{tab}", {
          params: { path: { ...at, player_id: id, tab } },
        }),
      ),
    compare: (ids: string[]) =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/compare", { params: { path: at, query: { ids } } })),
    searchPlayers: (search: string) =>
      settle(
        client.GET("/api/competitions/{key}/leagues/{league_id}/players", {
          params: { path: at, query: present({ search }) },
        }),
      ),
    /** The week being played, with its to-do list and its forecast. */
    week: () => settle(client.GET("/api/competitions/{key}/leagues/{league_id}/week", { params: { path: at } })),
    /** Another week of the season, as played or as it projects; the week being played is `week`. */
    weekOf: (week: number) =>
      settle(
        client.GET("/api/competitions/{key}/leagues/{league_id}/weeks/{week}", { params: { path: { ...at, week } } }),
      ),
    /** One day of a week, both sides as slotted on it; with no `day`, today where the week holds it, else its first. */
    dayOf: (week: number, day: string | null) =>
      settle(
        client.GET("/api/competitions/{key}/leagues/{league_id}/weeks/{week}/day", {
          params: { path: { ...at, week }, query: day ? { day } : {} },
        }),
      ),
    /** The real games of any week of the season, the week being played included. */
    /** Every club's games over the league's lineup periods from `week`; the one being played with none. */
    scheduleGrid: (week: number | null) =>
      settle(
        client.GET("/api/competitions/{key}/leagues/{league_id}/grid", {
          params: { path: at, query: week === null ? {} : { week } },
        }),
      ),
    gamesOf: (week: number) =>
      settle(
        client.GET("/api/competitions/{key}/leagues/{league_id}/weeks/{week}/games", {
          params: { path: { ...at, week } },
        }),
      ),
    season: () => settle(client.GET("/api/competitions/{key}/leagues/{league_id}/season", { params: { path: at } })),
    moves: () => settle(client.GET("/api/competitions/{key}/leagues/{league_id}/moves", { params: { path: at } })),
    /** The moves worth making over the periods ahead, and when. */
    planner: () =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/planner", { params: { path: at } })),
    /** Every settled week against every category, with each category's record; empty in a points league. */
    profile: () =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/season/profile", { params: { path: at } })),
    /** The build chosen, the builds the roster fits best, and what the chosen one changes; empty in a points league. */
    build: () => settle(client.GET("/api/competitions/{key}/leagues/{league_id}/build", { params: { path: at } })),
    /** Keep a build for the league; answered with the plan under it. */
    chooseBuild: (build: components["schemas"]["Build"]) =>
      settle(client.PUT("/api/competitions/{key}/leagues/{league_id}/build", { params: { path: at }, body: build })),
    /** The trade the chosen build points to: the player it would sell, shopped under it; kept for the day. */
    buildBuy: () =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/build/buy", { params: { path: at } })),
    /** How good the calls have been: each week's chance against its result, each streamer and trade graded. */
    accuracy: () =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/accuracy", { params: { path: at } })),
    /** The season played read for luck: record against all-play, every team's luck, your lineups against the best. */
    luck: () => settle(client.GET("/api/competitions/{key}/leagues/{league_id}/luck", { params: { path: at } })),
    /** Every team's playoff race this week: what this week's results clinch or end; null once the regular season is over. */
    race: () => settle(client.GET("/api/competitions/{key}/leagues/{league_id}/race", { params: { path: at } })),
    /** A team's next few weeks: your own unless another team is named. */
    outlook: (team = "") =>
      settle(
        team
          ? client.GET("/api/competitions/{key}/leagues/{league_id}/teams/{team_id}/outlook", {
              params: { path: { ...at, team_id: team } },
            })
          : client.GET("/api/competitions/{key}/leagues/{league_id}/outlook", { params: { path: at } }),
      ),
    trades: () => settle(client.GET("/api/competitions/{key}/leagues/{league_id}/trades", { params: { path: at } })),
    /** Whether the league takes trades now, and why not: asked before shopping a player or weighing an offer. */
    tradeWindow: () =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/trades/window", { params: { path: at } })),
    /** The trades you made, each beside its call as an offer, with both sides' scoring since. */
    tradeLog: () =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/trades/log", { params: { path: at } })),
    /**
     * An offer received, priced as a trade: the other team, who you would give and who you would get. Its call is
     * kept for the trade log, so this is the offer weighed as received, never a what-if.
     */
    offer: ({
      team_id,
      giving_ids,
      receiving_ids,
    }: {
      team_id: string;
      giving_ids: readonly string[];
      receiving_ids: readonly string[];
    }) =>
      settle(
        client.POST("/api/competitions/{key}/leagues/{league_id}/trades/offer", {
          params: { path: at },
          body: { team_id, giving_ids: [...giving_ids], receiving_ids: [...receiving_ids] },
        }),
      ),
    /** The counters to an offer received worth sending back, each pitched on the partner's needs. */
    counters: ({
      team_id,
      giving_ids,
      receiving_ids,
    }: {
      team_id: string;
      giving_ids: readonly string[];
      receiving_ids: readonly string[];
    }) =>
      settle(
        client.GET("/api/competitions/{key}/leagues/{league_id}/trades/offer/counters", {
          params: { path: at, query: { team_id, giving_ids: [...giving_ids], receiving_ids: [...receiving_ids] } },
        }),
      ),
    /** One of your players shopped: the trades giving him, with every team or `team_id`, each called as an offer. */
    shop: ({ player_id, team_id }: { player_id: string; team_id: string | null }) =>
      settle(
        client.GET("/api/competitions/{key}/leagues/{league_id}/trades/shop", {
          params: { path: at, query: team_id === null ? { player_id } : { player_id, team_id } },
        }),
      ),
    teams: () => settle(client.GET("/api/competitions/{key}/leagues/{league_id}/teams", { params: { path: at } })),
    /** Whose share of the game is moving: yours, and the rising roles on the wire and the league's rosters. */
    trends: () =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/players/trends", { params: { path: at } })),
    /** Every team's needs, yours first. */
    needs: () => settle(client.GET("/api/competitions/{key}/leagues/{league_id}/teams/needs", { params: { path: at } })),
    /** How each manager plays, from the season's moves, and what blind bids have won. */
    managers: () =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/teams/managers", { params: { path: at } })),
    teamRoster: (team: string, order: Loose<PlayerOrder> = {}) =>
      settle(
        client.GET("/api/competitions/{key}/leagues/{league_id}/teams/{team_id}/roster", {
          params: { path: { ...at, team_id: team }, query: present(order) },
        }),
      ),
    /** The players on your roster you marked untouchable. */
    untouchables: () =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/untouchables", { params: { path: at } })),
    /** Mark one player untouchable or clear his mark; answered with every untouchable after it. */
    markUntouchable: (mark: components["schemas"]["UntouchableMark"]) =>
      settle(
        client.POST("/api/competitions/{key}/leagues/{league_id}/untouchables", { params: { path: at }, body: mark }),
      ),
    /** The moves you planned for a later day, soonest first. */
    plans: () => settle(client.GET("/api/competitions/{key}/leagues/{league_id}/plans", { params: { path: at } })),
    /** Plan a move for its day; answered with every move planned after it. A drop of an untouchable is refused. */
    plan: (draft: components["schemas"]["PlannedMoveDraft"]) =>
      settle(client.POST("/api/competitions/{key}/leagues/{league_id}/plans", { params: { path: at }, body: draft })),
    /** Change one planned move, keeping its id; answered with every move planned after it. */
    replan: (moveId: string, draft: components["schemas"]["PlannedMoveDraft"]) =>
      settle(
        client.PUT("/api/competitions/{key}/leagues/{league_id}/plans/{move_id}", {
          params: { path: { ...at, move_id: moveId } },
          body: draft,
        }),
      ),
    /** Forget one planned move; answered with every move planned after it. */
    unplan: (moveId: string) =>
      settle(
        client.DELETE("/api/competitions/{key}/leagues/{league_id}/plans/{move_id}", {
          params: { path: { ...at, move_id: moveId } },
        }),
      ),
    /** The free agents you starred to watch for a role opening. */
    watchlist: () => settle(client.GET("/api/competitions/{key}/leagues/{league_id}/watchlist", { params: { path: at } })),
    /** Star one player or clear his star; answered with the watchlist after it. */
    markWatched: (mark: components["schemas"]["WatchMark"]) =>
      settle(client.POST("/api/competitions/{key}/leagues/{league_id}/watchlist", { params: { path: at }, body: mark })),
    decide: (decision: ItemDecision) =>
      settle(
        client.POST("/api/competitions/{key}/leagues/{league_id}/items", { params: { path: at }, body: decision }),
      ),
    freeAgents: (query: Loose<FreeAgentQuery> = {}) =>
      settle(
        client.GET("/api/competitions/{key}/leagues/{league_id}/free-agents", {
          params: { path: at, query: present(query) },
        }),
      ),
    /** The calls already made on these free agents, without asking the model. */
    freeAgentCalls: (playerIds: string[]) =>
      settle(
        client.GET("/api/competitions/{key}/leagues/{league_id}/free-agents/calls", {
          params: { path: at, query: { ids: playerIds } },
        }),
      ),
    /** Ask the model for a call on each of these free agents. */
    judgeFreeAgents: (playerIds: string[]) =>
      settle(
        client.POST("/api/competitions/{key}/leagues/{league_id}/free-agents/calls", {
          params: { path: at },
          body: { player_ids: playerIds },
        }),
      ),
    /** Judge the week's to-do list, or return the kept judgment where nothing has changed. */
    judge: () => settle(client.POST("/api/competitions/{key}/leagues/{league_id}/judgment", { params: { path: at } })),
    /** The kept judgment, without asking the model. */
    judgment: () =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/judgment", { params: { path: at } })),
    /** How current the league's pages are: when the platform last said so, how it is read, how much is stale. */
    freshness: () =>
      settle(client.GET("/api/competitions/{key}/leagues/{league_id}/freshness", { params: { path: at } })),
    /** Drop what the server keeps of this league that a move or a new week changes. */
    refresh: () =>
      settle(client.POST("/api/competitions/{key}/leagues/{league_id}/refresh", { params: { path: at } })),
    /** Open the assistant's conversation in this league; asked through `api.ask`. */
    openChat: () => settle(client.POST("/api/competitions/{key}/leagues/{league_id}/chats", { params: { path: at } })),
  };
}

export const api = {
  competitions: () => settle(client.GET("/api/competitions")),
  capabilities: () => settle(client.GET("/api/capabilities")),
  inbox: () => settle(client.GET("/api/inbox")),
  /** Pin a league to head the landing page, or take its pin off; answered with every league pinned. */
  pin: (pin: components["schemas"]["LeaguePin"]) => settle(client.POST("/api/pins", { body: pin })),
  leagues: (key: string) => settle(client.GET("/api/competitions/{key}/leagues", { params: { path: { key } } })),
  league: leagueApi,
  /** What has been said in a conversation: the server keeps it, so a reopened chat shows it. */
  turns: (chatId: string) => settle(client.GET("/api/chats/{chat_id}", { params: { path: { chat_id: chatId } } })),
  /** Ask the next question with what is on screen; answered with every turn so far, the answer last. */
  ask: (chatId: string, message: string, onScreen: Subject[] = []) =>
    settle(
      client.POST("/api/chats/{chat_id}/turns", {
        params: { path: { chat_id: chatId } },
        body: { message, on_screen: onScreen },
      }),
    ),
  settings: () => settle(client.GET("/api/settings")),
  saveSettings: (values: Record<string, string>) => settle(client.PUT("/api/settings", { body: { values } })),
  /** Start a platform's login, named as a remedy names it: `yahoo`. */
  login: (platform: string) =>
    settle(client.POST("/api/platforms/{platform}/login", { params: { path: { platform } } })),
  loginState: (platform: string) =>
    settle(client.GET("/api/platforms/{platform}/login", { params: { path: { platform } } })),
  /** Renew a platform's session cookie from the person's browser: answers how many cookies, never a value. */
  renewSession: (platform: string) =>
    settle(client.POST("/api/platforms/{platform}/session/refresh", { params: { path: { platform } } })),
  /** When a platform's browser sync last stored anything, and which leagues it holds. */
  captureStatus: (platform: string) =>
    settle(client.GET("/api/platforms/{platform}/capture", { params: { path: { platform } } })),
};
