/**
 * Every v2 endpoint the Python app still answers, each translated to its v1
 * route (the old → new table in the contract's notes): the path and method it
 * moved from, a `me` team as the v1 route for your own, a member PUT/DELETE as
 * the v1 POST with its flag. `relay` then checks the answer against the v2
 * schema. An endpoint ported to TypeScript replaces its line here.
 */
import { Api, type Competition } from "@fo/api"
import { PremierLeague } from "@fo/competitions"
import { NotConfiguredError, UnknownCompetitionError } from "@fo/domain"
import { FplClient } from "@fo/platforms"
import { Config, Effect, Option } from "effect"
import { HttpServerResponse, type HttpMethod } from "effect/http"
import { HttpApiBuilder } from "effect/http-api"
import { failure } from "./Failures"
import { PortMatrix } from "./PortMatrix"
import { Proxy } from "./Proxy"
import { Relay } from "./Relay"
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
    return handlers.handleAll({
      health: () => Effect.succeed({ status: "ok" as const }),
      capabilities: (r) => relay(r, get("/api/capabilities")),
      competitions: (r) => relay(r, get("/api/competitions")),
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
    const { relay } = yield* Relay
    return handlers.handleAll({
      list: (r) => relay(r, get(v1Path("api", "competitions", keyOf(r.params), "leagues"))),
    })
  }),
)

export const MarksLive = HttpApiBuilder.group(
  Api,
  "marks",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    const pin = (params: LeagueParams, pinned: boolean) =>
      v1("POST", "/api/pins", undefined, { key: keyOf(params), league_id: params.league_id, pinned })
    const untouchable = (params: LeagueParams & { readonly player_id: string }, untouchable: boolean) =>
      v1("POST", at(params, "untouchables"), undefined, { player_id: params.player_id, untouchable })
    const watched = (params: LeagueParams & { readonly player_id: string }, watched: boolean) =>
      v1("POST", at(params, "watchlist"), undefined, { player_id: params.player_id, watched })
    return handlers.handleAll({
      pin: (r) => relay(r, pin(r.params, true)),
      unpin: (r) => relay(r, pin(r.params, false)),
      untouchables: (r) => relay(r, get(at(r.params, "untouchables"))),
      markUntouchable: (r) => relay(r, untouchable(r.params, true)),
      clearUntouchable: (r) => relay(r, untouchable(r.params, false)),
      watchlist: (r) => relay(r, get(at(r.params, "watchlist"))),
      watch: (r) => relay(r, watched(r.params, true)),
      unwatch: (r) => relay(r, watched(r.params, false)),
      decideItem: (r) =>
        relay(r, v1("POST", at(r.params, "items"), undefined, { ...r.payload, key: r.params.item_key })),
    })
  }),
)

/**
 * The FPL manager whose leagues these are: `FPL_ENTRY_ID`, read per request
 * because the Python app's Settings page can change it while both run.
 */
const fplEntry = Config.option(Config.Int("FPL_ENTRY_ID")).pipe(
  Effect.orElseSucceed(() => Option.none<number>()),
  Effect.flatMap(
    Option.match({
      onNone: () => Effect.fail(NotConfiguredError.of("FPL (Fantasy Premier League)", "FPL_ENTRY_ID")),
      onSome: Effect.succeed,
    }),
  ),
)

/** A team's v1 route: your own has its own, anyone else's sits under `teams/{id}`. */
const ofTeam = (params: LeagueParams & { readonly team: string }, route: string) =>
  params.team === MINE ? at(params, route) : at(params, "teams", params.team, route)

export const LeagueLive = HttpApiBuilder.group(
  Api,
  "league",
  Effect.fnUntraced(function* (handlers) {
    const matrix = yield* PortMatrix
    const { relay } = yield* Relay
    const fpl = yield* FplClient
    return handlers.handleAll({
      freshness: (r) => relay(r, get(at(r.params, "freshness"))),
      refresh: (r) => relay(r, v1("POST", at(r.params, "refresh"))),
      teams: (r) =>
        matrix.serves("teams", keyOf(r.params))
          ? Effect.flatMap(fplEntry, (entryId) => PremierLeague.teams(entryId, r.params.league_id)).pipe(
              Effect.provideService(FplClient, fpl),
              Effect.catch((error) => Effect.succeed(failure(error))),
            )
          : relay(r, get(at(r.params, "teams"))),
      needs: (r) => relay(r, get(at(r.params, "teams", "needs"))),
      managers: (r) => relay(r, get(at(r.params, "teams", "managers"))),
      roster: (r) => relay(r, get(ofTeam(r.params, "roster"), r.query)),
      outlook: (r) => relay(r, get(ofTeam(r.params, "outlook"))),
    })
  }),
)

export const PlayersLive = HttpApiBuilder.group(
  Api,
  "players",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    return handlers.handleAll({
      search: (r) => relay(r, get(at(r.params, "players"), r.query)),
      compare: (r) => relay(r, get(at(r.params, "compare"), r.query)),
      trends: (r) => relay(r, get(at(r.params, "players", "trends"))),
      detail: (r) => relay(r, get(at(r.params, "players", r.params.player_id))),
      section: (r) => relay(r, get(at(r.params, "players", r.params.player_id, "tabs", r.params.section))),
      shop: (r) =>
        relay(r, get(at(r.params, "trades", "shop"), { player_id: r.params.player_id, team_id: r.query.team_id })),
    })
  }),
)

/** `default` asks v1 for its own default day: today where the week holds it, else its first. */
const DEFAULT_DAY = "default"

export const WeekLive = HttpApiBuilder.group(
  Api,
  "week",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    return handlers.handleAll({
      current: (r) => relay(r, get(at(r.params, "week"))),
      week: (r) => relay(r, get(at(r.params, "weeks", r.params.week))),
      games: (r) => relay(r, get(at(r.params, "weeks", r.params.week, "games"))),
      day: (r) =>
        relay(
          r,
          get(at(r.params, "weeks", r.params.week, "day"), {
            day: r.params.day === DEFAULT_DAY ? undefined : r.params.day,
          }),
        ),
      schedule: (r) => relay(r, get(at(r.params, "grid"), r.query)),
    })
  }),
)

export const FreeAgentsLive = HttpApiBuilder.group(
  Api,
  "freeAgents",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    return handlers.handleAll({
      page: (r) => relay(r, get(at(r.params, "free-agents"), r.query)),
      calls: (r) => relay(r, get(at(r.params, "free-agents", "calls"), r.query)),
      judge: (r) => relay(r, v1("POST", at(r.params, "free-agents", "calls"), undefined, r.payload)),
    })
  }),
)

export const SeasonLive = HttpApiBuilder.group(
  Api,
  "season",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    return handlers.handleAll({
      season: (r) => relay(r, get(at(r.params, "season"))),
      profile: (r) => relay(r, get(at(r.params, "season", "profile"))),
      luck: (r) => relay(r, get(at(r.params, "luck"))),
      race: (r) => relay(r, get(at(r.params, "race"))),
      accuracy: (r) => relay(r, get(at(r.params, "accuracy"))),
      build: (r) => relay(r, get(at(r.params, "build"))),
      chooseBuild: (r) => relay(r, v1("PUT", at(r.params, "build"), undefined, r.payload)),
      buys: (r) => relay(r, get(at(r.params, "build", "buy"))),
    })
  }),
)

export const MovesLive = HttpApiBuilder.group(
  Api,
  "moves",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    return handlers.handleAll({
      made: (r) => relay(r, get(at(r.params, "moves"))),
      suggested: (r) => relay(r, get(at(r.params, "planner"))),
      planned: (r) => relay(r, get(at(r.params, "plans"))),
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
    const { relay } = yield* Relay
    return handlers.handleAll({
      suggested: (r) => relay(r, get(at(r.params, "trades"))),
      window: (r) => relay(r, get(at(r.params, "trades", "window"))),
      made: (r) => relay(r, get(at(r.params, "trades", "log"))),
      // v1's POST keeps the call for the trade log; its GET is a what-if.
      evaluateOffer: (r) => relay(r, v1("POST", at(r.params, "trades", "offer"), undefined, r.payload)),
      counters: (r) => relay(r, get(at(r.params, "trades", "offer", "counters"), r.query)),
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
