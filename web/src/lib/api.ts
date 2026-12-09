/**
 * The API client.
 *
 * Its types are not written here: each call is an endpoint of the contract
 * (`@fo/api`), whose schemas are the server's own models (`@fo/domain`). A
 * call's parameters, body and answer are the endpoint's, encoded and decoded
 * by its schemas, so a route the server does not serve, or one changed to
 * answer something else, fails to compile here instead of handing a component
 * the wrong shape.
 *
 * Every call is an Effect failing with `ApiError`: the condition the server
 * named, whichever endpoint declared it, since a page renders them alike.
 */
import type { ItemDecisionBody } from "@fo/api";
import type { Build, ErrorCode, FrontOfficeError, PlannedMoveDraft, Remedy, Subject } from "@fo/domain";
import { wire } from "@/lib/wire";
import { Effect, Schema } from "effect";
import type { HttpClientError } from "effect/http";
import type { ErrorBody, FreeAgentQuery, PlayerOrder } from "@/lib/types";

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

/**
 * The failure a response carries.
 *
 * The server sends every failure as an `ErrorBody`. A response without one
 * never reached it — a proxy with the server down — and says so by its status.
 */
export function failure(body: ErrorBody | null, status: string): ApiError {
  const { detail, code, remedy } = body ?? { detail: `The server did not answer (${status}).`, code: "error" as const, remedy: null };

  return new ApiError({ message: detail, code, remedy });
}

/** What a call can fail with: a condition the endpoint declares, no answer, or an answer the contract does not read. */
type CallError = FrontOfficeError | HttpClientError.HttpClientError | Schema.SchemaError;

/** Any failure of a call as the one the page reads: the server's condition, or why there was none. */
function asApiError(error: CallError): ApiError {
  if (error._tag === "HttpClientError") return failure(null, error.response ? String(error.response.status) : "no response");

  if (error._tag === "SchemaError") {
    return new ApiError({ message: "The server answered in a shape this page does not read.", code: "error", remedy: null });
  }

  return failure({ detail: error.detail, code: error.code, remedy: error.remedy }, "");
}

/**
 * The contract's client, loaded and built once, on the first call: it carries
 * every answer's schema, which the first paint does not need (`lib/client.ts`).
 */
const client = Effect.runSync(
  Effect.cached(Effect.flatMap(Effect.promise(() => import("@/lib/client")), (loaded) => loaded.client)),
);

type Client = Effect.Success<typeof client>;

/** One call of the client, its failure read as the page reads every one. */
function call<A, E extends CallError>(ask: (api: Client) => Effect.Effect<A, E>): Effect.Effect<A, ApiError> {
  return Effect.flatMap(client, ask).pipe(Effect.mapError(asApiError));
}

/** A query's parameters, any of them left out or `undefined`. */
type Loose<Query> = { [K in keyof Query]?: Query[K] | undefined };

/** `query` without the values left empty, so the server applies its own default. */
function present<Query extends object>(query: Loose<Query>): Query {
  // SAFETY: only keys whose value is empty are dropped, and every such key is optional in a query.
  return Object.fromEntries(Object.entries(query).filter(([, value]) => value !== "" && value !== undefined)) as Query;
}

/** A registry entry as the contract's paths name it: a competition on one platform. */
interface Entry {
  readonly competition: string;
  readonly platform: string;
}

/**
 * The competition and platform an entry's key names: `premier-league-fpl` is
 * `premier-league` on `fpl`. A platform's name never holds a dash, so the key
 * splits at its last one, the inverse of how the registry joins them.
 */
export function entryOf(key: string): Entry {
  const at = key.lastIndexOf("-");

  return { competition: key.slice(0, at), platform: key.slice(at + 1) };
}

/** `me`: your own team, wherever a route takes a team. */
const MINE = "me";

/** Everything asked of one league, addressed by its entry's key and its id. */
export function leagueApi(key: string, league: string) {
  const at = { ...entryOf(key), league_id: league };
  const player = (id: string) => ({ ...at, player_id: id });

  return {
    roster: (order: Loose<PlayerOrder> = {}) =>
      call((api) => api.league.roster({ params: { ...at, team: MINE }, query: present(order) })),
    player: (id: string) => call((api) => api.players.detail({ params: player(id) })),
    /** One tab of his drawer read only when opened (`PlayerDetail.deferred`). */
    playerTab: (id: string, tab: string) => call((api) => api.players.section({ params: { ...player(id), section: tab } })),
    compare: (ids: string[]) => call((api) => api.players.compare({ params: at, query: { ids } })),
    searchPlayers: (search: string) => call((api) => api.players.search({ params: at, query: present({ search }) })),
    /** The week being played, with its to-do list and its forecast. */
    week: () => call((api) => api.week.current({ params: at })),
    /** Another week of the season, as played or as it projects; the week being played is `week`. */
    weekOf: (week: number) => call((api) => api.week.week({ params: { ...at, week } })),
    /** One day of a week, both sides as slotted on it; with no `day`, today where the week holds it, else its first. */
    dayOf: (week: number, day: string | null) => call((api) => api.week.day({ params: { ...at, week, day: day ?? "default" } })),
    /** Every club's games over the league's lineup periods from `week`; the one being played with none. */
    scheduleGrid: (week: number | null) =>
      call((api) => api.week.schedule({ params: at, query: week === null ? {} : { week } })),
    /** The real games of any week of the season, the week being played included. */
    gamesOf: (week: number) => call((api) => api.week.games({ params: { ...at, week } })),
    season: () => call((api) => api.season.season({ params: at })),
    moves: () => call((api) => api.moves.made({ params: at })),
    /** The moves worth making over the periods ahead, and when. */
    planner: () => call((api) => api.moves.suggested({ params: at })),
    /** Every settled week against every category, with each category's record; empty in a points league. */
    profile: () => call((api) => api.season.profile({ params: at })),
    /** The build chosen, the builds the roster fits best, and what the chosen one changes; empty in a points league. */
    build: () => call((api) => api.season.build({ params: at })),
    /** Keep a build for the league; answered with the plan under it. */
    chooseBuild: (build: Build) => call((api) => api.season.chooseBuild({ params: at, payload: build })),
    /** The trade the chosen build points to: the player it would sell, shopped under it; kept for the day. */
    buildBuy: () => call((api) => api.season.buys({ params: at })),
    /** How good the calls have been: each week's chance against its result, each streamer and trade graded. */
    accuracy: () => call((api) => api.season.accuracy({ params: at })),
    /** The season played read for luck: record against all-play, every team's luck, your lineups against the best. */
    luck: () => call((api) => api.season.luck({ params: at })),
    /** Every team's playoff race this week: what this week's results clinch or end; null once the regular season is over. */
    race: () => call((api) => api.season.race({ params: at })),
    /** A team's next few weeks: your own unless another team is named. */
    outlook: (team = "") => call((api) => api.league.outlook({ params: { ...at, team: team || MINE } })),
    trades: () => call((api) => api.trades.suggested({ params: at })),
    /** Whether the league takes trades now, and why not: asked before shopping a player or weighing an offer. */
    tradeWindow: () => call((api) => api.trades.window({ params: at })),
    /** The trades you made, each beside its call as an offer, with both sides' scoring since. */
    tradeLog: () => call((api) => api.trades.made({ params: at })),
    /**
     * An offer received, priced as a trade: the other team, who you would give and who you would get. Its call is
     * kept for the trade log, so this is the offer weighed as received, never a what-if.
     */
    offer: (offer: { team_id: string; giving_ids: readonly string[]; receiving_ids: readonly string[] }) =>
      call((api) => api.trades.evaluateOffer({ params: at, payload: offer })),
    /** The counters to an offer received worth sending back, each pitched on the partner's needs. */
    counters: (offer: { team_id: string; giving_ids: readonly string[]; receiving_ids: readonly string[] }) =>
      call((api) => api.trades.counters({ params: at, query: offer })),
    /** One of your players shopped: the trades giving him, with every team or `team_id`, each called as an offer. */
    shop: ({ player_id, team_id }: { player_id: string; team_id: string | null }) =>
      call((api) => api.players.shop({ params: player(player_id), query: team_id === null ? {} : { team_id } })),
    teams: () => call((api) => api.league.teams({ params: at })),
    /** Whose share of the game is moving: yours, and the rising roles on the wire and the league's rosters. */
    trends: () => call((api) => api.players.trends({ params: at })),
    /** Every team's needs, yours first. */
    needs: () => call((api) => api.league.needs({ params: at })),
    /** How each manager plays, from the season's moves, and what blind bids have won. */
    managers: () => call((api) => api.league.managers({ params: at })),
    teamRoster: (team: string, order: Loose<PlayerOrder> = {}) =>
      call((api) => api.league.roster({ params: { ...at, team }, query: present(order) })),
    /** The players on your roster you marked untouchable. */
    untouchables: () => call((api) => api.marks.untouchables({ params: at })),
    /** Mark one player untouchable or clear his mark; answered with every untouchable after it. */
    markUntouchable: ({ player_id, untouchable }: { player_id: string; untouchable: boolean }) =>
      call((api) =>
        untouchable
          ? api.marks.markUntouchable({ params: player(player_id) })
          : api.marks.clearUntouchable({ params: player(player_id) }),
      ),
    /** The moves you planned for a later day, soonest first. */
    plans: () => call((api) => api.moves.planned({ params: at })),
    /** Plan a move for its day; answered with every move planned after it. A drop of an untouchable is refused. */
    plan: (draft: PlannedMoveDraft) => call((api) => api.moves.plan({ params: at, payload: draft })),
    /** Change one planned move, keeping its id; answered with every move planned after it. */
    replan: (moveId: string, draft: PlannedMoveDraft) =>
      call((api) => api.moves.replan({ params: { ...at, move_id: moveId }, payload: draft })),
    /** Forget one planned move; answered with every move planned after it. */
    unplan: (moveId: string) => call((api) => api.moves.unplan({ params: { ...at, move_id: moveId } })),
    /** The free agents you starred to watch for a role opening. */
    watchlist: () => call((api) => api.marks.watchlist({ params: at })),
    /** Star one player or clear his star; answered with the watchlist after it. */
    markWatched: ({ player_id, watched }: { player_id: string; watched: boolean }) =>
      call((api) =>
        watched ? api.marks.watch({ params: player(player_id) }) : api.marks.unwatch({ params: player(player_id) }),
      ),
    /** Dismiss, snooze or restore one to-do item. */
    decide: ({ key: item, ...decision }: typeof ItemDecisionBody.Type & { key: string }) =>
      call((api) => api.marks.decideItem({ params: { ...at, item_key: item }, payload: decision })),
    freeAgents: (query: Loose<FreeAgentQuery> = {}) =>
      call((api) => api.freeAgents.page({ params: at, query: present(query) })),
    /** The calls already made on these free agents, without asking the model. */
    freeAgentCalls: (playerIds: string[]) => call((api) => api.freeAgents.calls({ params: at, query: { ids: playerIds } })),
    /** Ask the model for a call on each of these free agents. */
    judgeFreeAgents: (playerIds: string[]) =>
      call((api) => api.freeAgents.judge({ params: at, payload: { player_ids: playerIds } })),
    /** Judge the week's to-do list, or keep the judgment where nothing has changed; answered with the judgment. */
    judge: () => call((api) => api.judgment.judge({ params: at })),
    /** The kept judgment, without asking the model. */
    judgment: () => call((api) => api.judgment.latest({ params: at })),
    /** How current the league's pages are: when the platform last said so, how it is read, how much is stale. */
    freshness: () => call((api) => api.league.freshness({ params: at })),
    /** Drop what the server keeps of this league that a move or a new week changes. */
    refresh: () => call((api) => api.league.refresh({ params: at })),
    /** Open the assistant's conversation in this league; asked through `api.ask`. */
    openChat: () => call((api) => api.chat.open({ params: at })),
  };
}

export const api = {
  competitions: () => call((api) => api.system.competitions()),
  capabilities: () => call((api) => api.system.capabilities()),
  inbox: () => call((api) => api.system.inbox()),
  /** Pin a league to head the landing page, or take its pin off; answered with every league pinned. */
  pin: ({ key, league_id, pinned }: { key: string; league_id: string; pinned: boolean }) =>
    call((api) =>
      pinned
        ? api.marks.pin({ params: { ...entryOf(key), league_id } })
        : api.marks.unpin({ params: { ...entryOf(key), league_id } }),
    ),
  leagues: (key: string) => call((api) => api.leagues.list({ params: entryOf(key) })),
  league: leagueApi,
  /** What has been said in a conversation: the server keeps it, so a reopened chat shows it. */
  turns: (chatId: string) => call((api) => api.chat.turns({ params: { chat_id: chatId } })),
  /** Ask the next question with what is on screen; answered with every turn so far, the answer last. */
  ask: (chatId: string, message: string, onScreen: Subject[] = []) =>
    call((api) => api.chat.ask({ params: { chat_id: chatId }, payload: { message, on_screen: onScreen } })),
  settings: () => call((api) => api.settings.read()),
  /** Change the settings named; those left out keep their values, and an empty value clears one. */
  saveSettings: (values: Record<string, string>) => call((api) => api.settings.update({ payload: { values } })),
  /** Start a platform's login, named as a remedy names it: `yahoo`. */
  login: (platform: string) => call((api) => api.platforms.login({ params: { platform } })),
  loginState: (platform: string) => call((api) => api.platforms.loginState({ params: { platform } })),
  /** Renew a platform's session cookie from the person's browser: answers how many cookies, never a value. */
  renewSession: (platform: string) => call((api) => api.platforms.renewSession({ params: { platform } })),
  /** When a platform's browser sync last stored anything, and which leagues it holds. */
  captureStatus: (platform: string) => call((api) => api.platforms.captureStatus({ params: { platform } })),
  /** Fetch again what a platform holds stale, of one league or every one where `league` is empty; answers at once. */
  startSync: (platform: string, league: string) =>
    call((api) => api.platforms.sync({ params: { platform }, query: league === "" ? {} : { league } })),
  /** How the last sync asked of a platform went: running, done, or failed and why. */
  syncRun: (platform: string) => call((api) => api.platforms.syncRun({ params: { platform } })),
};
