/**
 * Every v2 endpoint, each translated to its v1 route (the old → new table in
 * the contract's notes): the path and method it moved from, a `me` team as
 * the v1 route for your own, a member PUT/DELETE as the v1 POST with its flag.
 * `relay` then checks the Python app's answer against the v2 schema. An
 * endpoint ported to TypeScript is `serve`d: answered by the provider for the
 * entries the port matrix lists, and relayed for every other.
 */
import { Api, type Competition } from "@fo/api"
import { Accuracy, Builds, Comparing, Lists, Logs, Luck, Managers, Planning, Week, Wire } from "@fo/application"
import { Order, type Provider, type Stores, UnknownCompetitionError, UnsupportedError } from "@fo/domain"
import { Effect, Option } from "effect"
import { HttpServerResponse, type HttpMethod } from "effect/http"
import { HttpApiBuilder } from "effect/http-api"
import { Kept } from "./Kept"
import * as Presenting from "./Presenting"
import { Proxy } from "./Proxy"
import { flagsOf, Registry } from "./Registry"
import { Relay } from "./Relay"
import { Serve, unanswered } from "./Serve"
import { type V1Request, v1League, v1Path } from "./V1"

type Query = V1Request["query"]

const v1 = (method: HttpMethod.HttpMethod, path: string, query?: Query, body?: unknown): V1Request => ({
  method,
  path,
  ...(query === undefined ? {} : { query }),
  ...(body === undefined ? {} : { body }),
})

const get = (path: string, query?: Query) => v1("GET", path, query)

interface LeagueParams {
  readonly competition: string
  readonly platform: string
  readonly league_id: string
}

/** A path under a league's v1 routes. */
const at = (params: LeagueParams, ...rest: ReadonlyArray<string | number>) => v1Path(...v1League(params), ...rest)

/** The entry's flat key, as the v1 routes and the pins read it. */
const keyOf = (params: { readonly competition: string; readonly platform: string }) =>
  `${params.competition}-${params.platform}`

/** `me` is your own team, which v1 reads from its own route. */
const MINE = "me"

export const SystemLive = HttpApiBuilder.group(
  Api,
  "system",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    const registry = yield* Registry
    /** Python's list, each entry answered here flagged by what its provider offers. */
    const flagged = (answer: ReadonlyArray<Competition> | HttpServerResponse.HttpServerResponse) =>
      HttpServerResponse.isHttpServerResponse(answer)
        ? answer
        : answer.map((competition) =>
            Option.match(registry.find(competition.competition, competition.platform), {
              onNone: () => competition,
              onSome: (entry) => ({ ...competition, ...flagsOf(entry) }),
            }),
          )
    return handlers.handleAll({
      health: () => Effect.succeed({ status: "ok" as const }),
      capabilities: (r) => relay(r, get("/api/capabilities")),
      competitions: (r) => relay<ReadonlyArray<Competition>, never>(r, get("/api/competitions")).pipe(Effect.map(flagged)),
      platforms: (r) =>
        relay<ReadonlyArray<Competition>, never>(r, get("/api/competitions")).pipe(
          Effect.flatMap(
            (
              answer,
            ): Effect.Effect<
              ReadonlyArray<Competition> | HttpServerResponse.HttpServerResponse,
              UnknownCompetitionError
            > => {
              if (HttpServerResponse.isHttpServerResponse(answer)) return Effect.succeed(answer)
              const entries = answer.filter((entry) => entry.competition === r.params.competition)
              return entries.length > 0
                ? Effect.succeed(entries)
                : Effect.fail(new UnknownCompetitionError({ detail: `No competition '${r.params.competition}'.` }))
            },
          ),
        ),
      inbox: (r) => relay(r, get("/api/inbox")),
      pins: (r) => relay(r, get("/api/pins")),
    })
  }),
)

export const SettingsLive = HttpApiBuilder.group(
  Api,
  "settings",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    return handlers.handleAll({
      read: (r) => relay(r, get("/api/settings")),
      // v1's PUT already merges: keys left out are kept.
      update: (r) => relay(r, v1("PUT", "/api/settings", undefined, r.payload)),
    })
  }),
)

const platform = (name: string, ...rest: ReadonlyArray<string>) => v1Path("api", "platforms", name, ...rest)

/** The bookmark's `leagues`, repeated or comma-separated, as the one comma-separated value v1 reads. */
const csv = (leagues: ReadonlyArray<string> = []) =>
  leagues
    .flatMap((value) => value.split(","))
    .filter((league) => league !== "")
    .join(",")

const plan = (name: string, leagues?: ReadonlyArray<string>) => {
  const listed = csv(leagues)
  return `${platform(name, "capture", "plan")}${listed === "" ? "" : `?leagues=${encodeURIComponent(listed)}`}`
}

/**
 * The sync bookmark's routes are forwarded whole, not relayed: it calls from
 * the platform's own page, so it needs the Python app's CORS and Private
 * Network Access headers, and its body (up to 48 MB) is passed on unread.
 */
export const PlatformsLive = HttpApiBuilder.group(
  Api,
  "platforms",
  Effect.fnUntraced(function* (handlers) {
    const proxy = yield* Proxy
    const { relay } = yield* Relay
    return handlers
      .handle("loginState", (r) => relay(r, get(platform(r.params.platform, "login"))))
      .handle("login", (r) => relay(r, v1("POST", platform(r.params.platform, "login"))))
      .handle("renewSession", (r) => relay(r, v1("POST", platform(r.params.platform, "session", "refresh"))))
      .handle("sync", (r) => relay(r, v1("POST", platform(r.params.platform, "sync"), { league: r.query.league })))
      .handle("syncRun", (r) => relay(r, get(platform(r.params.platform, "sync"))))
      .handle("captureStatus", (r) => relay(r, get(platform(r.params.platform, "capture"))))
      .handle("capturePlan", (r) => proxy.forward(r.request, plan(r.params.platform, r.query.leagues)))
      .handleRaw("ingest", (r) => proxy.forward(r.request, platform(r.params.platform, "capture")))
      .handle("legacyCapturePlan", (r) => proxy.forward(r.request, plan("yahoo", r.query.leagues)))
      .handleRaw("legacyIngest", (r) => proxy.forward(r.request, platform("yahoo", "capture")))
  }),
)

export const LeaguesLive = HttpApiBuilder.group(
  Api,
  "leagues",
  Effect.fnUntraced(function* (handlers) {
    const { serve } = yield* Serve
    return handlers.handleAll({
      list: (r) =>
        serve(r, "leagues.list", (provider) => Option.some(provider.core.listLeagues), get(v1Path("api", "competitions", keyOf(r.params), "leagues"))),
    })
  }),
)

export const MarksLive = HttpApiBuilder.group(
  Api,
  "marks",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    const { serve } = yield* Serve
    const registry = yield* Registry
    const kept = yield* Kept
    const pin = (params: LeagueParams, pinned: boolean) =>
      v1("POST", "/api/pins", undefined, { key: keyOf(params), league_id: params.league_id, pinned })
    const untouchable = (params: LeagueParams & { readonly player_id: string }, untouchable: boolean) =>
      v1("POST", at(params, "untouchables"), undefined, { player_id: params.player_id, untouchable })
    const watched = (params: LeagueParams & { readonly player_id: string }, watched: boolean) =>
      v1("POST", at(params, "watchlist"), undefined, { player_id: params.player_id, watched })
    return handlers.handleAll({
      pin: (r) => relay(r, pin(r.params, true)),
      unpin: (r) => relay(r, pin(r.params, false)),
      // Read here; marking and clearing stay the Python app's, the lists' one writer.
      untouchables: (r) =>
        serve(
          r,
          "marks.untouchables",
          (provider) =>
            Option.some(
              Effect.gen(function* () {
                const entry = Option.getOrThrow(registry.find(r.params.competition, r.params.platform))
                const squad = Option.getOrUndefined(yield* entry.squad)
                const held = Effect.map(provider.core.roster(r.params.league_id), (cards) => cards.map((card) => card.player_id))
                return yield* Lists.listedUntouchables(kept.untouchables, entry.key, r.params.league_id, squad, held)
              }),
            ),
          get(at(r.params, "untouchables")),
        ),
      markUntouchable: (r) => relay(r, untouchable(r.params, true)),
      clearUntouchable: (r) => relay(r, untouchable(r.params, false)),
      watchlist: (r) =>
        serve(
          r,
          "marks.watchlist",
          () => Option.some(Lists.watchlist(kept.watchlists, keyOf(r.params), r.params.league_id)),
          get(at(r.params, "watchlist")),
        ),
      watch: (r) => relay(r, watched(r.params, true)),
      unwatch: (r) => relay(r, watched(r.params, false)),
      decideItem: (r) =>
        relay(r, v1("POST", at(r.params, "items"), undefined, { ...r.payload, key: r.params.item_key })),
    })
  }),
)

/** A team's v1 route: your own has its own, anyone else's sits under `teams/{id}`. */
const ofTeam = (params: LeagueParams & { readonly team: string }, route: string) =>
  params.team === MINE ? at(params, route) : at(params, "teams", params.team, route)

export const LeagueLive = HttpApiBuilder.group(
  Api,
  "league",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    const { serve } = yield* Serve
    const registry = yield* Registry
    return handlers.handleAll({
      freshness: (r) =>
        serve(
          r,
          "league.freshness",
          (provider) =>
            Option.map(provider.ports.FreshnessProvider, (port) =>
              Effect.map(port.freshness(r.params.league_id), (found) => {
                // Whether the session renews from the browser here, and syncs from it: the entry's, not the provider's.
                const entry = Option.getOrUndefined(registry.find(r.params.competition, r.params.platform))
                return { ...found, renews: entry?.renews ?? false, syncs: entry?.syncs ?? false }
              }),
            ),
          get(at(r.params, "freshness")),
        ),
      refresh: (r) => relay(r, v1("POST", at(r.params, "refresh"))),
      teams: (r) => serve(r, "league.teams", (provider) => Option.some(provider.core.teams(r.params.league_id)), get(at(r.params, "teams"))),
      needs: (r) => serve(r, "league.needs", unanswered, get(at(r.params, "teams", "needs"))),
      managers: (r) =>
        serve(
          r,
          "league.managers",
          (provider) =>
            Option.map(provider.ports.MoveLogProvider, (port) => Effect.map(port.moveLog(r.params.league_id), Managers.profile)),
          get(at(r.params, "teams", "managers")),
        ),
      // Ordered as a page of the wire is. Each card's call on his price is said as the trade window says
      // (`CallsSaid`) and kept for the accuracy page (`MarketLog.observe`) only where a card carries one: no
      // competition answered here reads a price call, so both leave the cards as they are.
      roster: (r) =>
        serve(
          r,
          "league.roster",
          (provider) =>
            Option.some(
              Effect.map(
                r.params.team === MINE ? provider.core.roster(r.params.league_id) : provider.core.rosterOf(r.params.league_id, r.params.team),
                (cards) => Order.ordered(Order.playerOrder(r.query), cards),
              ),
            ),
          get(ofTeam(r.params, "roster"), r.query),
        ),
      outlook: (r) =>
        serve(
          r,
          "league.outlook",
          (provider) =>
            Option.map(provider.ports.OutlookProvider, (port) =>
              port.weeksAhead(r.params.league_id, r.params.team === MINE ? "" : r.params.team),
            ),
          get(ofTeam(r.params, "outlook")),
        ),
    })
  }),
)

export const PlayersLive = HttpApiBuilder.group(
  Api,
  "players",
  Effect.fnUntraced(function* (handlers) {
    const { serve } = yield* Serve
    return handlers.handleAll({
      search: (r) =>
        serve(
          r,
          "players.search",
          (provider) => Option.map(provider.ports.PlayerSearchProvider, (port) => port.searchPlayers(r.params.league_id, r.query.search ?? "")),
          get(at(r.params, "players"), r.query),
        ),
      // Each drawer's call on his price is said as the trade window says (`CallsSaid`) only where it carries one:
      // no competition answered here reads a price call, so the drawers are left as they are.
      compare: (r) =>
        serve(
          r,
          "players.compare",
          (provider) =>
            Option.some(
              Effect.flatMap(
                Effect.forEach(r.query.ids, (id) => provider.core.player(r.params.league_id, id)),
                Comparing.comparison,
              ),
            ),
          get(at(r.params, "compare"), r.query),
        ),
      trends: (r) =>
        serve(
          r,
          "players.trends",
          (provider) => Option.map(provider.ports.UsageTrendProvider, (port) => port.usageTrends(r.params.league_id)),
          get(at(r.params, "players", "trends")),
        ),
      // The call on his price is kept for the accuracy page (`MarketLog.observe`) and said as the trade window says
      // only where the drawer carries one: none answered here does, so the drawer is answered as it is.
      detail: (r) =>
        serve(
          r,
          "players.detail",
          (provider) => Option.some(provider.core.player(r.params.league_id, r.params.player_id)),
          get(at(r.params, "players", r.params.player_id)),
        ),
      section: (r) =>
        serve(r, "players.section", unanswered, get(at(r.params, "players", r.params.player_id, "tabs", r.params.section))),
      shop: (r) =>
        serve(r, "players.shop", unanswered, get(at(r.params, "trades", "shop"), { player_id: r.params.player_id, team_id: r.query.team_id })),
    })
  }),
)

/** The week engine over the entry a request names, which `serve` has found already: its key, squad and stores. */
const weekEngine =
  (registry: Registry["Service"], kept: Stores.Stores) =>
  (params: { readonly competition: string; readonly platform: string }, provider: Provider) =>
    Effect.gen(function* () {
      const entry = Option.getOrThrow(registry.find(params.competition, params.platform))
      const squad = yield* entry.squad
      return Week.make({ key: entry.key, stores: kept, ...(Option.isSome(squad) ? { squad: () => squad.value } : {}) }, provider)
    })

/** `default` asks v1 for its own default day: today where the week holds it, else its first. */
const DEFAULT_DAY = "default"

export const WeekLive = HttpApiBuilder.group(
  Api,
  "week",
  Effect.fnUntraced(function* (handlers) {
    const { serve } = yield* Serve
    const engine = weekEngine(yield* Registry, yield* Kept)
    return handlers.handleAll({
      // The week engine's: the provider's week with the moves left, the forecast, the plans due, the watchlist,
      // the verdicts and the decisions, each failing alone. What it keeps on a read (the moves suggested, the
      // week's first forecast) is written only where this server owns the scope; the inbox keeps them otherwise.
      current: (r) =>
        serve(
          r,
          "week.current",
          (provider) =>
            Option.some(
              Effect.flatMap(engine(r.params, provider), (week) => Effect.map(week.week(r.params.league_id), Presenting.week)),
            ),
          get(at(r.params, "week")),
        ),
      week: (r) =>
        serve(
          r,
          "week.week",
          (provider) => Option.map(provider.ports.WeekBrowsingProvider, (port) => port.weekOf(r.params.league_id, r.params.week)),
          get(at(r.params, "weeks", r.params.week)),
        ),
      games: (r) =>
        serve(
          r,
          "week.games",
          (provider) => Option.map(provider.ports.WeekBrowsingProvider, (port) => port.gamesOf(r.params.league_id, r.params.week)),
          get(at(r.params, "weeks", r.params.week, "games")),
        ),
      day: (r) =>
        serve(
          r,
          "week.day",
          unanswered,
          get(at(r.params, "weeks", r.params.week, "day"), {
            day: r.params.day === DEFAULT_DAY ? undefined : r.params.day,
          }),
        ),
      schedule: (r) =>
        serve(
          r,
          "week.schedule",
          (provider) => Option.map(provider.ports.ScheduleGridProvider, (port) => port.scheduleGrid(r.params.league_id, r.query.week)),
          get(at(r.params, "grid"), r.query),
        ),
    })
  }),
)

export const FreeAgentsLive = HttpApiBuilder.group(
  Api,
  "freeAgents",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    const { serve } = yield* Serve
    const engine = weekEngine(yield* Registry, yield* Kept)
    return handlers.handleAll({
      page: (r) => {
        const query = Order.playerQuery(r.query)
        return serve(
          r,
          "freeAgents.page",
          (provider) =>
            Wire.answers(provider, query)
              ? Option.some(Wire.page(provider, r.params.league_id, query))
              : Wire.answersByNeeds(provider, query)
                ? Option.some(
                    Effect.flatMap(engine(r.params, provider), (week) =>
                      Effect.flatMap(week.byNeeds(r.params.league_id, query), (found) => Wire.budgeted(provider, r.params.league_id, found)),
                    ),
                  )
                : Option.none(),
          get(at(r.params, "free-agents"), r.query),
        )
      },
      calls: (r) => serve(r, "freeAgents.calls", unanswered, get(at(r.params, "free-agents", "calls"), r.query)),
      judge: (r) => relay(r, v1("POST", at(r.params, "free-agents", "calls"), undefined, r.payload)),
    })
  }),
)

export const SeasonLive = HttpApiBuilder.group(
  Api,
  "season",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    const { serve } = yield* Serve
    const registry = yield* Registry
    const kept = yield* Kept
    return handlers.handleAll({
      // The week engine's season adds each team's playoff chance where the competition simulates its season, which
      // none answered here does: the provider's schedule is the answer as it is.
      season: (r) => serve(r, "season.season", (provider) => Option.some(provider.core.schedule(r.params.league_id)), get(at(r.params, "season"))),
      profile: (r) =>
        serve(
          r,
          "season.profile",
          (provider) => Option.some(Effect.map(provider.core.schedule(r.params.league_id), (schedule) => Builds.categoryProfile(schedule.season))),
          get(at(r.params, "season", "profile")),
        ),
      luck: (r) =>
        serve(
          r,
          "season.luck",
          (provider) => Option.map(provider.ports.SeasonResultsProvider, (port) => Effect.map(port.seasonResults(r.params.league_id), Luck.seasonLuck)),
          get(at(r.params, "luck")),
        ),
      race: (r) => serve(r, "season.race", unanswered, get(at(r.params, "race"))),
      // Whatever the competition keeps or reads of its calls, graded; what it settles and replays is kept only where
      // this server owns the scope, as the Python app keeps the same on its own reads.
      accuracy: (r) =>
        serve(
          r,
          "season.accuracy",
          (provider) =>
            Option.some(
              Effect.gen(function* () {
                const entry = Option.getOrThrow(registry.find(r.params.competition, r.params.platform))
                return yield* Accuracy.accuracy(
                  {
                    key: entry.key,
                    stores: kept,
                    forecasts: Option.map(provider.ports.ForecastProvider, (port) => ({
                      matchup: (league: string) => port.matchupInput(league),
                      playedWeeks: port.playedWeeks,
                      playedMatchups: port.playedMatchups,
                    })),
                    weekOf: Option.map(provider.ports.WeekBrowsingProvider, (port) => port.weekOf),
                    projections: Option.map(provider.ports.ProjectionHistoryProvider, (port) => port.projectedGames),
                    market: (league, playerId) => Effect.map(provider.core.player(league, playerId), (detail) => detail.market),
                  },
                  r.params.league_id,
                )
              }),
            ),
          get(at(r.params, "accuracy")),
        ),
      // A league won on points has no build to fit; one won on categories is basketball's, ported with it.
      build: (r) =>
        serve(
          r,
          "season.build",
          (provider) =>
            Option.some(
              Effect.flatMap(provider.core.schedule(r.params.league_id), (schedule) =>
                Builds.scoresCategories(Builds.categoryProfile(schedule.season))
                  ? Effect.fail(new UnsupportedError({ detail: "A build of a league won on categories is not answered here yet." }))
                  : Effect.succeed(Builds.EMPTY_PLAN),
              ),
            ),
          get(at(r.params, "build")),
        ),
      chooseBuild: (r) => relay(r, v1("PUT", at(r.params, "build"), undefined, r.payload)),
      // A buy is a trade shopped under the build: none where the competition cannot shop.
      buys: (r) =>
        serve(
          r,
          "season.buys",
          (provider) => (provider.elsewhere.has("ShopProvider") ? Option.none() : Option.some(Effect.succeed(Builds.NO_BUYS))),
          get(at(r.params, "build", "buy")),
        ),
    })
  }),
)

export const MovesLive = HttpApiBuilder.group(
  Api,
  "moves",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    const { serve } = yield* Serve
    const registry = yield* Registry
    const kept = yield* Kept
    const engine = weekEngine(registry, kept)
    return handlers.handleAll({
      // Newest first, each with how it has gone where the competition can say what its players scored since.
      made: (r) =>
        serve(
          r,
          "moves.made",
          (provider) =>
            Option.some(
              Effect.gen(function* () {
                const entry = Option.getOrThrow(registry.find(r.params.competition, r.params.platform))
                const made = yield* Logs.madeMoves(kept.moves, entry.key, r.params.league_id)
                return yield* Option.match(provider.ports.OutcomeProvider, {
                  onNone: () => Effect.succeed(made),
                  onSome: (port) => Logs.withOutcomes(made, port, r.params.league_id),
                })
              }),
            ),
          get(at(r.params, "moves")),
        ),
      // The moves worth making over the periods ahead, when to make each, and when to keep a free one for later.
      suggested: (r) =>
        serve(
          r,
          "moves.suggested",
          (provider) =>
            Option.map(provider.ports.MovePlanProvider, (port) => Effect.map(port.planInputs(r.params.league_id), Planning.planMoves)),
          get(at(r.params, "planner")),
        ),
      // Read here; planning, editing and forgetting a move stay the Python app's, the plans' one writer.
      planned: (r) =>
        serve(
          r,
          "moves.planned",
          (provider) => Option.some(Effect.flatMap(engine(r.params, provider), (week) => week.plans.listed(r.params.league_id))),
          get(at(r.params, "plans")),
        ),
      plan: (r) => relay(r, v1("POST", at(r.params, "plans"), undefined, r.payload)),
      replan: (r) => relay(r, v1("PUT", at(r.params, "plans", r.params.move_id), undefined, r.payload)),
      unplan: (r) => relay(r, v1("DELETE", at(r.params, "plans", r.params.move_id))),
    })
  }),
)

export const TradesLive = HttpApiBuilder.group(
  Api,
  "trades",
  Effect.fnUntraced(function* (handlers) {
    const { serve } = yield* Serve
    return handlers.handleAll({
      suggested: (r) => serve(r, "trades.suggested", unanswered, get(at(r.params, "trades"))),
      window: (r) => serve(r, "trades.window", unanswered, get(at(r.params, "trades", "window"))),
      made: (r) => serve(r, "trades.made", unanswered, get(at(r.params, "trades", "log"))),
      // v1's POST keeps the call for the trade log; its GET is a what-if.
      evaluateOffer: (r) => serve(r, "trades.evaluateOffer", unanswered, v1("POST", at(r.params, "trades", "offer"), undefined, r.payload)),
      counters: (r) => serve(r, "trades.counters", unanswered, get(at(r.params, "trades", "offer", "counters"), r.query)),
    })
  }),
)

export const JudgmentLive = HttpApiBuilder.group(
  Api,
  "judgment",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    return handlers.handleAll({
      latest: (r) => relay(r, get(at(r.params, "judgment"))),
      // v1 answers a judgment with its report alone; v2 with the judgment as the
      // week page reads it back, so the client reads one shape.
      judge: (r) => relay(r, v1("POST", at(r.params, "judgment")), get(at(r.params, "judgment"))),
    })
  }),
)

export const ChatLive = HttpApiBuilder.group(
  Api,
  "chat",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    return handlers.handleAll({
      open: (r) => relay(r, v1("POST", at(r.params, "chats"))),
      turns: (r) => relay(r, get(v1Path("api", "chats", r.params.chat_id))),
      ask: (r) => relay(r, v1("POST", v1Path("api", "chats", r.params.chat_id, "turns"), undefined, r.payload)),
    })
  }),
)
