import { CacheWrites } from "@fo/platforms"
import { Config, Context, Effect, Layer } from "effect"

/** Everything ported so far, as `group.endpoint@key`. */
export const PORTED = [
  "leagues.list@premier-league-fpl",
  "league.freshness@premier-league-fpl",
  "league.teams@premier-league-fpl",
  "league.roster@premier-league-fpl",
  "players.search@premier-league-fpl",
  "freeAgents.page@premier-league-fpl",
  "league.outlook@premier-league-fpl",
  "players.detail@premier-league-fpl",
  "players.compare@premier-league-fpl",
  "week.current@premier-league-fpl",
  "week.week@premier-league-fpl",
  "week.games@premier-league-fpl",
  "week.schedule@premier-league-fpl",
  "players.trends@premier-league-fpl",
  "season.season@premier-league-fpl",
  "league.managers@premier-league-fpl",
  "moves.made@premier-league-fpl",
  "moves.planned@premier-league-fpl",
  "moves.suggested@premier-league-fpl",
  "season.profile@premier-league-fpl",
  "season.luck@premier-league-fpl",
  "season.accuracy@premier-league-fpl",
  "season.build@premier-league-fpl",
  "season.buys@premier-league-fpl",
  "marks.untouchables@premier-league-fpl",
  "marks.watchlist@premier-league-fpl",
  // What the game has no port for: refused here as Python refuses it.
  "league.needs@premier-league-fpl",
  "season.race@premier-league-fpl",
  "trades.suggested@premier-league-fpl",
  "trades.window@premier-league-fpl",
  "trades.made@premier-league-fpl",
  "trades.evaluateOffer@premier-league-fpl",
  "trades.counters@premier-league-fpl",
  "players.shop@premier-league-fpl",
  "players.section@premier-league-fpl",
  "week.day@premier-league-fpl",
  "freeAgents.calls@premier-league-fpl",
  // The model's judgment and the assistant, wherever the provider renders its own prompt.
  "judgment.latest@premier-league-fpl",
  "judgment.judge@premier-league-fpl",
  "chat.open@premier-league-fpl",
]

/**
 * The stores a competition's reads keep, each with every endpoint that
 * writes it: this server becomes a store's one writer (plan §3.1) only once
 * it serves every one of them, so the Python app is never left writing a
 * scope this server also writes.
 *
 * FPL's gameweek xP (`premier_league/pregame.py`) is kept by each read of the
 * players before a deadline. The Python app's one remaining reader of it, the
 * accuracy page, reads only finished gameweeks, whose rows no longer change,
 * so its memo of them cannot go stale.
 */
export const KEPT: ReadonlyArray<{ readonly scope: string; readonly key: string; readonly writers: ReadonlyArray<string> }> = [
  {
    scope: "items/fpl-xp:*",
    key: "premier-league-fpl",
    writers: ["league.roster", "players.search", "freeAgents.page", "players.detail", "week.week"],
  },
  // The week's suggestions and its first forecast, kept by every read of the week: the inbox's too, which reads
  // every competition's to-do list in one request and stays the Python app's, so these stay its to write.
  { scope: "items/moves:premier-league-fpl:*", key: "premier-league-fpl", writers: ["week.current", "system.inbox"] },
  {
    scope: "items/forecasts:premier-league-fpl:*",
    key: "premier-league-fpl",
    writers: ["week.current", "system.inbox", "season.accuracy"],
  },
  // The week's judgment, kept by judging it: the Python app only reads it (the week's verdicts, the inbox's).
  { scope: "answers/scout:premier-league-fpl:*", key: "premier-league-fpl", writers: ["judgment.judge"] },
]

/**
 * Which (endpoint, competition entry) pairs this server answers itself; every
 * other request to a ported route still goes to the Python app. Ported per pair
 * rather than per route, because routes are competition-generic and providers
 * are not: FPL can be wholly here while NBA still proxies.
 */
export class PortMatrix extends Context.Service<
  PortMatrix,
  {
    readonly serves: (endpoint: string, key: string) => boolean
    /** Whether a request is also asked of the Python app and the answers compared (`FO_SHADOW`). */
    readonly shadow: boolean
  }
>()("@fo/server/PortMatrix") {
  /**
   * `FO_PORTED`, as `group.endpoint@key` pairs separated by commas; by default
   * every pair ported so far. `none` (or any list naming no pair) sends
   * everything to Python. `FO_SHADOW=1` compares each answer given here with
   * the Python app's, logging where they differ.
   */
  static readonly layer = Layer.effect(
    PortMatrix,
    Effect.gen(function* () {
      const pairs = yield* served
      const shadow = yield* Config.Boolean("FO_SHADOW").pipe(Config.withDefault(false))
      return { serves: (endpoint, key) => pairs.has(`${endpoint}@${key}`), shadow }
    }),
  )
}

const served = Config.String("FO_PORTED").pipe(
  Config.withDefault(PORTED.join(",")),
  Effect.map((listed) => new Set(listed.split(",").map((pair) => pair.trim()))),
)

/**
 * The cache keys this server writes: `FO_TS_WRITES` where it is set, else
 * each store in `KEPT` whose every writer it serves.
 */
export const WritesLive = Layer.effect(
  CacheWrites.CacheWrites,
  Effect.gen(function* () {
    const listed = yield* Config.option(Config.String("FO_TS_WRITES"))
    if (listed._tag === "Some") return yield* CacheWrites.parse(listed.value)
    const pairs = yield* served
    const owned = KEPT.filter(({ key, writers }) => writers.every((endpoint) => pairs.has(`${endpoint}@${key}`)))
    return yield* CacheWrites.parse(owned.map(({ scope }) => scope).join(","))
  }),
)
