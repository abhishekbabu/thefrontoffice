import {
  Accuracy,
  Build,
  BuildBuys,
  BuildPlan,
  Capture,
  CapturePlan,
  CaptureReceipt,
  CaptureStatus,
  CategoryProfile,
  Counters,
  Freshness,
  ItemMark,
  Judgment,
  LeagueRef,
  LeagueSchedule,
  LoggedMove,
  ManagerProfiles,
  MovePlan,
  Offer,
  OfferVerdict,
  Outlook,
  PinnedLeagues,
  PlannedMoveDraft,
  PlayerCall,
  PlayerCard,
  PlayerComparison,
  PlayerDetail,
  PlayerPage,
  PlayerRef,
  PlayoffRace,
  RenewedSession,
  RosterPlan,
  ScheduleGrid,
  SeasonLuck,
  Shopping,
  Slate,
  Summary,
  TeamNeeds,
  TeamRef,
  TradeLog,
  TradeWindow,
  Trades,
  Untouchables,
  UsageTrends,
  Watchlist,
} from "@fo/domain"
import { Schema } from "effect"
import { HttpApi, HttpApiEndpoint, HttpApiGroup, HttpApiSchema, OpenApi } from "effect/http-api"
import * as Errors from "./Errors"
import { LeagueScope, OpenLeague, Port, Refusals, Requires, RequiresAI } from "./Middleware"
import {
  Capabilities,
  ChatRequest,
  Competition,
  Inbox,
  JudgeRequest,
  LoginState,
  Refreshed,
  SettingsGroup,
  SettingsUpdate,
  SyncRun,
  Thread,
  Turn,
} from "./Models"

/** What `/api/health` answers as soon as the server serves, reading no platform. */
export const Health = Schema.Struct({ status: Schema.Literal("ok") }).annotate({ identifier: "Health" })

/**
 * Where everything about one league lives: the competition, the platform its
 * league is on, and the league. Nested rather than one `nba-yahoo` key, so
 * `GET /api/competitions/:competition/platforms` can say where a sport runs.
 */
export const LEAGUE = "/api/competitions/:competition/platforms/:platform/leagues/:league_id"

/** A registry entry: a competition on one platform. */
export const EntryParams = {
  competition: Schema.String.annotate({ description: "Which competition: 'nba', 'nfl', 'premier-league'." }),
  platform: Schema.String.annotate({ description: "Which platform its leagues are on: 'yahoo', 'sleeper', 'fpl'." }),
}

/** One league of an entry. */
export const LeagueParams = { ...EntryParams, league_id: Schema.String }

/** A team: `me` for yours (`TeamRef.is_mine`), else its id. `me` is reserved, so no team is named it. */
export const TeamParam = Schema.String.annotate({ description: "`me` for your own team, else the team's id." })

/** A column to order players by, and which way; left out, the competition's own ranking. */
export const PlayerOrder = {
  sort: Schema.optionalKey(Schema.String),
  descending: Schema.optionalKey(Schema.Boolean),
}

/** A page of free agents: ordered, filtered, and where it starts. */
export const PlayerQuery = {
  ...PlayerOrder,
  offset: Schema.optionalKey(Schema.Int.check(Schema.isGreaterThanOrEqualTo(0))),
  limit: Schema.optionalKey(Schema.Int.check(Schema.isBetween({ minimum: 1, maximum: 200 }))),
  position: Schema.optionalKey(Schema.String),
  club: Schema.optionalKey(Schema.String),
  search: Schema.optionalKey(Schema.String),
  view: Schema.optionalKey(Schema.String),
  pickup: Schema.optionalKey(Schema.Literals(["streamer", "keeper"])),
  ids: Schema.optionalKey(Schema.Array(Schema.String)),
}

/** An offer as a query: the other team, who you would give and who you would get. */
export const OfferQuery = {
  team_id: Schema.String,
  giving_ids: Schema.Array(Schema.String),
  receiving_ids: Schema.Array(Schema.String),
}

/** How many players a comparison holds: `MAX_COMPARED` in `domain/models/players.py`. */
export const MAX_COMPARED = 4

/** A to-do item's decision, addressed by the item rather than carrying its key. */
export const ItemDecisionBody = Schema.Struct({
  decision: Schema.Literals(["dismiss", "snooze", "restore"]),
  fingerprint: Schema.optionalKey(Schema.String),
  until: Schema.optionalKey(Schema.NullOr(Schema.String)),
}).annotate({ identifier: "ItemDecisionBody" })

const created = HttpApiSchema.status(201)
const accepted = HttpApiSchema.status(202)

/** Health, what the installation offers, and what spans leagues. */
export class SystemGroup extends HttpApiGroup.make("system").add(
  HttpApiEndpoint.get("health", "/api/health", { success: Health }),
  HttpApiEndpoint.get("capabilities", "/api/capabilities", { success: Capabilities }),
  HttpApiEndpoint.get("competitions", "/api/competitions", { success: Schema.Array(Competition) }),
  HttpApiEndpoint.get("platforms", "/api/competitions/:competition/platforms", {
    params: { competition: EntryParams.competition },
    success: Schema.Array(Competition),
    error: Errors.UnknownCompetition,
  }),
  HttpApiEndpoint.get("inbox", "/api/inbox", { success: Inbox }),
  HttpApiEndpoint.get("pins", "/api/pins", { success: PinnedLeagues }),
) {}

/** The app's own settings, as `.env` holds them. */
export class SettingsApi extends HttpApiGroup.make("settings").add(
  HttpApiEndpoint.get("read", "/api/settings", { success: Schema.Array(SettingsGroup) }),
  HttpApiEndpoint.patch("update", "/api/settings", {
    payload: SettingsUpdate,
    success: Schema.Array(SettingsGroup),
    error: [Errors.UnknownSetting, Errors.SettingsUnwritable],
  }),
) {}

const PLATFORM = "/api/platforms/:platform"
const platform = { platform: EntryParams.platform }

/** The capture routes the bookmark's own code calls: answered for Yahoo wherever an older bookmark asks. */
const LEGACY_CAPTURE = "/api/yahoo/capture"

/** A platform's own way in: its login, its session renewed from the browser, its sync and the sync bookmark. */
export class PlatformsGroup extends HttpApiGroup.make("platforms")
  .add(
    HttpApiEndpoint.get("loginState", `${PLATFORM}/login`, {
      params: platform,
      success: LoginState,
      error: [Errors.NotFound, ...Errors.LeagueErrors],
    }),
    HttpApiEndpoint.post("login", `${PLATFORM}/login`, {
      params: platform,
      success: LoginState,
      error: [Errors.NotFound, ...Errors.LeagueErrors],
    }),
    HttpApiEndpoint.post("renewSession", `${PLATFORM}/session`, {
      params: platform,
      success: RenewedSession,
      error: [Errors.NotFound, ...Errors.LeagueErrors],
    }),
    HttpApiEndpoint.post("sync", `${PLATFORM}/sync`, {
      params: platform,
      query: { league: Schema.optionalKey(Schema.String) },
      success: SyncRun.pipe(accepted),
      error: Errors.NotFound,
    }),
    HttpApiEndpoint.get("syncRun", `${PLATFORM}/sync`, { params: platform, success: SyncRun, error: Errors.NotFound }),
    HttpApiEndpoint.get("captureStatus", `${PLATFORM}/capture`, {
      params: platform,
      success: CaptureStatus,
      error: Errors.NotFound,
    }),
    // `leagues` repeats (`?leagues=a&leagues=b`); a bookmark already installed
    // sends one comma-separated value, which reads the same.
    HttpApiEndpoint.get("capturePlan", `${PLATFORM}/capture/plan`, {
      params: platform,
      query: { leagues: Schema.optionalKey(Schema.Array(Schema.String)) },
      success: CapturePlan,
      error: Errors.NotFound,
    }),
    HttpApiEndpoint.post("ingest", `${PLATFORM}/capture`, {
      params: platform,
      payload: Capture,
      success: CaptureReceipt,
      error: [Errors.NotFound, ...Errors.LeagueErrors],
    }),
  )
  .add(
    HttpApiEndpoint.get("legacyCapturePlan", `${LEGACY_CAPTURE}/plan`, {
      query: { leagues: Schema.optionalKey(Schema.Array(Schema.String)) },
      success: CapturePlan,
      error: Errors.NotFound,
    }).annotate(OpenApi.Exclude, true),
    HttpApiEndpoint.post("legacyIngest", LEGACY_CAPTURE, {
      payload: Capture,
      success: CaptureReceipt,
      error: [Errors.NotFound, ...Errors.LeagueErrors],
    }).annotate(OpenApi.Exclude, true),
  ) {}

/** Every league an entry's account plays in. */
export class LeaguesGroup extends HttpApiGroup.make("leagues")
  .add(
    HttpApiEndpoint.get("list", "/api/competitions/:competition/platforms/:platform/leagues", {
      params: EntryParams,
      success: Schema.Array(LeagueRef),
    }),
  )
  .middleware(OpenLeague)
  .middleware(LeagueScope) {}

const player = { ...LeagueParams, player_id: Schema.String }

/** What the manager keeps about a league, written without reading its platform: pins, marks, stars, item decisions. */
export class MarksGroup extends HttpApiGroup.make("marks")
  .add(
    HttpApiEndpoint.put("pin", `${LEAGUE}/pin`, { params: LeagueParams, success: PinnedLeagues }),
    HttpApiEndpoint.delete("unpin", `${LEAGUE}/pin`, { params: LeagueParams, success: PinnedLeagues }),
    HttpApiEndpoint.get("untouchables", `${LEAGUE}/untouchables`, {
      params: LeagueParams,
      success: Untouchables,
    }).middleware(OpenLeague),
    HttpApiEndpoint.put("markUntouchable", `${LEAGUE}/untouchables/:player_id`, {
      params: player,
      success: Untouchables,
    }),
    HttpApiEndpoint.delete("clearUntouchable", `${LEAGUE}/untouchables/:player_id`, {
      params: player,
      success: Untouchables,
    }),
    HttpApiEndpoint.get("watchlist", `${LEAGUE}/watchlist`, { params: LeagueParams, success: Watchlist }),
    HttpApiEndpoint.put("watch", `${LEAGUE}/watchlist/:player_id`, { params: player, success: Watchlist }),
    HttpApiEndpoint.delete("unwatch", `${LEAGUE}/watchlist/:player_id`, { params: player, success: Watchlist }),
    HttpApiEndpoint.put("decideItem", `${LEAGUE}/items/:item_key`, {
      params: { ...LeagueParams, item_key: Schema.String },
      payload: ItemDecisionBody,
      success: ItemMark,
      error: Errors.ItemDecision,
    }),
  )
  .middleware(LeagueScope) {}

const team = { ...LeagueParams, team: TeamParam }

/** The league itself: how current it is, its teams, and each team's roster, outlook, needs and manager. */
export class LeagueGroup extends HttpApiGroup.make("league")
  .add(
    HttpApiEndpoint.get("freshness", `${LEAGUE}/freshness`, { params: LeagueParams, success: Freshness })
      .middleware(Requires)
      .annotate(Port, "FreshnessProvider"),
    HttpApiEndpoint.delete("refresh", `${LEAGUE}/cache`, { params: LeagueParams, success: Refreshed })
      .middleware(Requires)
      .annotate(Port, "LeagueRefreshProvider"),
    HttpApiEndpoint.get("teams", `${LEAGUE}/teams`, { params: LeagueParams, success: Schema.Array(TeamRef) }),
    HttpApiEndpoint.get("needs", `${LEAGUE}/teams/needs`, { params: LeagueParams, success: Schema.Array(TeamNeeds) })
      .middleware(Requires)
      .annotate(Port, "TeamNeedsProvider"),
    HttpApiEndpoint.get("managers", `${LEAGUE}/teams/managers`, { params: LeagueParams, success: ManagerProfiles })
      .middleware(Requires)
      .annotate(Port, "MoveLogProvider"),
    HttpApiEndpoint.get("roster", `${LEAGUE}/teams/:team/roster`, {
      params: team,
      query: PlayerOrder,
      success: Schema.Array(PlayerCard),
    }),
    HttpApiEndpoint.get("outlook", `${LEAGUE}/teams/:team/outlook`, { params: team, success: Outlook })
      .middleware(Requires)
      .annotate(Port, "OutlookProvider"),
  )
  .middleware(OpenLeague)
  .middleware(LeagueScope) {}

/** Players: found, opened, compared, trending, and shopped. */
export class PlayersGroup extends HttpApiGroup.make("players")
  .add(
    HttpApiEndpoint.get("search", `${LEAGUE}/players`, {
      params: LeagueParams,
      query: { search: Schema.optionalKey(Schema.String) },
      success: Schema.Array(PlayerRef),
    })
      .middleware(Requires)
      .annotate(Port, "PlayerSearchProvider"),
    HttpApiEndpoint.get("compare", `${LEAGUE}/players/compare`, {
      params: LeagueParams,
      query: { ids: Schema.Array(Schema.String).check(Schema.isMinLength(1), Schema.isMaxLength(MAX_COMPARED)) },
      success: PlayerComparison,
    }),
    HttpApiEndpoint.get("trends", `${LEAGUE}/players/trends`, { params: LeagueParams, success: UsageTrends })
      .middleware(Requires)
      .annotate(Port, "UsageTrendProvider"),
    HttpApiEndpoint.get("detail", `${LEAGUE}/players/:player_id`, { params: player, success: PlayerDetail }),
    HttpApiEndpoint.get("section", `${LEAGUE}/players/:player_id/sections/:section`, {
      params: { ...player, section: Schema.String },
      success: PlayerDetail,
    })
      .middleware(Requires)
      .annotate(Port, "PlayerTabProvider"),
    HttpApiEndpoint.get("shop", `${LEAGUE}/players/:player_id/trades`, {
      params: player,
      query: { team_id: Schema.optionalKey(Schema.String) },
      success: Shopping,
      error: Errors.TradingClosed,
    })
      .middleware(Requires)
      .annotate(Port, "ShopProvider"),
  )
  .middleware(OpenLeague)
  .middleware(LeagueScope) {}

const week = { ...LeagueParams, week: Schema.Int }

/** A week: the one being played, any other, a day of one, its games, and the schedule grid. */
export class WeekGroup extends HttpApiGroup.make("week")
  .add(
    HttpApiEndpoint.get("current", `${LEAGUE}/week`, { params: LeagueParams, success: Summary }),
    HttpApiEndpoint.get("week", `${LEAGUE}/weeks/:week`, { params: week, success: Summary })
      .middleware(Requires)
      .annotate(Port, "WeekBrowsingProvider"),
    HttpApiEndpoint.get("games", `${LEAGUE}/weeks/:week/games`, { params: week, success: Slate })
      .middleware(Requires)
      .annotate(Port, "WeekBrowsingProvider"),
    HttpApiEndpoint.get("day", `${LEAGUE}/weeks/:week/days/:day`, {
      params: {
        ...week,
        day: Schema.String.annotate({
          description: "An ISO date, or `default`: today where the week holds it, else its first day.",
        }),
      },
      success: Summary,
    })
      .middleware(Requires)
      .annotate(Port, "DayBrowsingProvider"),
    HttpApiEndpoint.get("schedule", `${LEAGUE}/schedule`, {
      params: LeagueParams,
      query: { week: Schema.optionalKey(Schema.Int) },
      success: ScheduleGrid,
    })
      .middleware(Requires)
      .annotate(Port, "ScheduleGridProvider"),
  )
  .middleware(OpenLeague)
  .middleware(LeagueScope) {}

/** The wire: a page of free agents, and the model's call on each. */
export class FreeAgentsGroup extends HttpApiGroup.make("freeAgents")
  .add(
    HttpApiEndpoint.get("page", `${LEAGUE}/free-agents`, {
      params: LeagueParams,
      query: PlayerQuery,
      success: PlayerPage,
    }),
    HttpApiEndpoint.get("calls", `${LEAGUE}/free-agents/calls`, {
      params: LeagueParams,
      query: { ids: Schema.Array(Schema.String).check(Schema.isMinLength(1)) },
      success: Schema.Array(PlayerCall),
    })
      .middleware(Requires)
      .annotate(Port, "WireProvider"),
    HttpApiEndpoint.post("judge", `${LEAGUE}/free-agents/calls`, {
      params: LeagueParams,
      payload: JudgeRequest,
      success: Schema.Array(PlayerCall),
      error: Errors.AiErrors,
    })
      .middleware(Requires)
      .annotate(Port, "WireProvider")
      .middleware(RequiresAI),
  )
  .middleware(OpenLeague)
  .middleware(LeagueScope) {}

/** The season: its schedule and standings, the category profile, luck, how good the calls were, and the build. */
export class SeasonGroup extends HttpApiGroup.make("season")
  .add(
    HttpApiEndpoint.get("season", `${LEAGUE}/season`, { params: LeagueParams, success: LeagueSchedule }),
    HttpApiEndpoint.get("profile", `${LEAGUE}/season/profile`, { params: LeagueParams, success: CategoryProfile }),
    HttpApiEndpoint.get("luck", `${LEAGUE}/season/luck`, { params: LeagueParams, success: SeasonLuck })
      .middleware(Requires)
      .annotate(Port, "SeasonResultsProvider"),
    // Null once the regular season is over.
    HttpApiEndpoint.get("race", `${LEAGUE}/season/race`, { params: LeagueParams, success: Schema.NullOr(PlayoffRace) })
      .middleware(Requires)
      .annotate(Port, "RaceProvider"),
    HttpApiEndpoint.get("accuracy", `${LEAGUE}/accuracy`, { params: LeagueParams, success: Accuracy }),
    HttpApiEndpoint.get("build", `${LEAGUE}/build`, { params: LeagueParams, success: BuildPlan }),
    HttpApiEndpoint.put("chooseBuild", `${LEAGUE}/build`, { params: LeagueParams, payload: Build, success: BuildPlan }),
    HttpApiEndpoint.get("buys", `${LEAGUE}/build/buys`, { params: LeagueParams, success: BuildBuys }),
  )
  .middleware(OpenLeague)
  .middleware(LeagueScope) {}

const move = { ...LeagueParams, move_id: Schema.String }

/** Moves: made, suggested by the planner, and planned by the manager for a later day. */
export class MovesGroup extends HttpApiGroup.make("moves")
  .add(
    HttpApiEndpoint.get("made", `${LEAGUE}/moves/made`, { params: LeagueParams, success: Schema.Array(LoggedMove) }),
    HttpApiEndpoint.get("suggested", `${LEAGUE}/moves/suggested`, { params: LeagueParams, success: MovePlan })
      .middleware(Requires)
      .annotate(Port, "MovePlanProvider"),
    HttpApiEndpoint.get("planned", `${LEAGUE}/moves/planned`, { params: LeagueParams, success: RosterPlan }),
    HttpApiEndpoint.post("plan", `${LEAGUE}/moves/planned`, {
      params: LeagueParams,
      payload: PlannedMoveDraft,
      success: RosterPlan.pipe(created),
    }),
    HttpApiEndpoint.put("replan", `${LEAGUE}/moves/planned/:move_id`, {
      params: move,
      payload: PlannedMoveDraft,
      success: RosterPlan,
    }),
    HttpApiEndpoint.delete("unplan", `${LEAGUE}/moves/planned/:move_id`, { params: move, success: RosterPlan }),
  )
  .middleware(OpenLeague)
  .middleware(LeagueScope) {}

/** Trades: suggested, whether the league takes them, made, an offer weighed and its counters. */
export class TradesGroup extends HttpApiGroup.make("trades")
  .add(
    HttpApiEndpoint.get("suggested", `${LEAGUE}/trades`, {
      params: LeagueParams,
      success: Trades,
      error: Errors.TradingClosed,
    }),
    HttpApiEndpoint.get("window", `${LEAGUE}/trades/window`, { params: LeagueParams, success: TradeWindow }),
    HttpApiEndpoint.get("made", `${LEAGUE}/trades/made`, { params: LeagueParams, success: TradeLog })
      .middleware(Requires)
      .annotate(Port, "TradeLogProvider"),
    HttpApiEndpoint.post("evaluateOffer", `${LEAGUE}/trades/offers`, {
      params: LeagueParams,
      payload: Offer,
      success: OfferVerdict,
      error: Errors.TradingClosed,
    })
      .middleware(Requires)
      .annotate(Port, "OfferProvider"),
    HttpApiEndpoint.get("counters", `${LEAGUE}/trades/counters`, {
      params: LeagueParams,
      query: OfferQuery,
      success: Counters,
      error: Errors.TradingClosed,
    })
      .middleware(Requires)
      .annotate(Port, "CounterProvider"),
  )
  .middleware(Requires)
  .annotate(Port, "TradeMarketProvider")
  .middleware(OpenLeague)
  .middleware(LeagueScope) {}

/** The model's judgment of the week's to-do list. */
export class JudgmentGroup extends HttpApiGroup.make("judgment")
  .add(
    HttpApiEndpoint.get("latest", `${LEAGUE}/judgment`, { params: LeagueParams, success: Schema.NullOr(Judgment) }),
    HttpApiEndpoint.post("judge", `${LEAGUE}/judgment`, {
      params: LeagueParams,
      success: Judgment,
      error: Errors.AiErrors,
    }).middleware(RequiresAI),
  )
  .middleware(OpenLeague)
  .middleware(LeagueScope) {}

/** A conversation with the assistant about a league. */
export class ChatGroup extends HttpApiGroup.make("chat").add(
  HttpApiEndpoint.post("open", `${LEAGUE}/chats`, { params: LeagueParams, success: Thread.pipe(created) })
    .middleware(RequiresAI)
    .middleware(OpenLeague)
    .middleware(LeagueScope),
  HttpApiEndpoint.get("turns", "/api/chats/:chat_id/turns", {
    params: { chat_id: Schema.String },
    success: Schema.Array(Turn),
    error: Errors.ChatExpired,
  }),
  HttpApiEndpoint.post("ask", "/api/chats/:chat_id/turns", {
    params: { chat_id: Schema.String },
    payload: ChatRequest,
    success: Schema.Array(Turn),
    error: [Errors.ChatExpired, Errors.SubjectGone, ...Errors.AiErrors, ...Errors.LeagueErrors],
  }).middleware(RequiresAI),
) {}

/**
 * The contract: every route the web reads, the server answers, and the
 * goldens decode. The gateway serves all of it, in TypeScript where a route is
 * ported and through the Python app where not.
 */
export class Api extends HttpApi.make("front-office")
  .add(SystemGroup)
  .add(SettingsApi)
  .add(PlatformsGroup)
  .add(LeaguesGroup)
  .add(MarksGroup)
  .add(LeagueGroup)
  .add(PlayersGroup)
  .add(WeekGroup)
  .add(FreeAgentsGroup)
  .add(SeasonGroup)
  .add(MovesGroup)
  .add(TradesGroup)
  .add(JudgmentGroup)
  .add(ChatGroup)
  .middleware(Refusals)
  .annotateMerge(OpenApi.annotations({ title: "The Front Office" })) {}
