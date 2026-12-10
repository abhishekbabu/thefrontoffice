import { Config, Context, DateTime, Duration, Effect, Layer, Option, Schema } from "effect"
import type { HttpClient } from "effect/http"
import * as DiskCache from "../DiskCache"
import * as JsonApiClient from "../Http"
import { parseUtc, wireOf } from "../Timestamps"
import { FplError, type FplFailure, FplUnavailableError } from "./Errors"
import {
  type Chip,
  type ChipPlay,
  type Club,
  type Entry,
  type Fixture,
  type Gameweek,
  type GameweekResult,
  type H2HMatch,
  type LiveStat,
  type MiniLeague,
  type PastSeason,
  type Pick,
  type Player,
  type PlayerGame,
  type PlayerSummary,
  POSITIONS,
  type Squad,
  type TableRow,
  type TransferMade,
} from "./Types"

/**
 * The read-only Fantasy Premier League API: `platforms/fpl/client.py`.
 *
 * One endpoint, `bootstrap-static`, carries the whole player universe, the
 * clubs and all 38 gameweeks, so almost every question is answered from one
 * cached fetch. Each read looks in the cache the Python app keeps, under the
 * same key and TTL, first; a miss goes to FPL and is stored only where this
 * server owns the key (`CacheWrites`).
 */

const BASE_URL = "https://fantasy.premierleague.com/api"

// TTLs from how quickly each endpoint moves: `client.py`'s, so either server reads the other's copy.
export const BOOTSTRAP_TTL = Duration.hours(6)
export const FIXTURES_TTL = Duration.minutes(2)
export const ENTRY_TTL = Duration.minutes(10)
export const HISTORY_TTL = Duration.hours(1)
export const LIVE_TTL = Duration.minutes(2)
export const PLAYER_SUMMARY_TTL = Duration.hours(1)
export const SETTLED_SUMMARY_TTL = Duration.days(7)
export const SEASON_FIXTURES_TTL = Duration.hours(1)
export const RESULTS_TTL = Duration.hours(12)
/** A finished gameweek's trimmed results are kept under this, by gameweek. */
export const RESULTS_KEY = "results_v3_"

/** The FPL cache directory's database: `FPL_CACHE_DIR`, `.fpl_cache` from where the server starts by default. */
export class FplCache extends Context.Service<FplCache, DiskCache.DiskCache>()("@fo/platforms/fpl/FplCache") {
  /**
   * Over the database `open` opens, which is the runtime's to say. A directory
   * Python has not written yet is an empty cache rather than a server that
   * will not start.
   */
  static readonly layer = (open: DiskCache.Open) =>
    DiskCache.layer(FplCache, {
      name: "fpl",
      directory: Config.String("FPL_CACHE_DIR").pipe(Config.withDefault(".fpl_cache")),
      open,
    })
}

// ── reading a payload as Python's client does ─────────────────────────

/** A field FPL may send as a number, a quoted number, a flag, or null, or leave out. */
const Loose = Schema.optional(Schema.NullOr(Schema.Union([Schema.Number, Schema.String, Schema.Boolean])))

/** `int(value or 0)`: nought for anything missing or empty. */
const int = (value: unknown): number => {
  if (!value) return 0
  if (typeof value === "boolean") return 1
  const n = typeof value === "number" ? value : Number(String(value).trim())
  return Number.isFinite(n) ? Math.trunc(n) : 0
}

/** `_number`: a value FPL quotes, as a float, `fallback` where it is null or no number. */
const num = (value: unknown, fallback = 0): number => {
  if (value === null || value === undefined) return fallback
  if (typeof value === "boolean") return Number(value)
  if (typeof value === "number") return value
  const text = String(value).trim()
  const n = Number(text)
  return text === "" || Number.isNaN(n) ? fallback : n
}

/** `str(value or "")`. */
const str = (value: unknown): string => (value === null || value === undefined || value === false || value === 0 ? "" : String(value))

/** `_order`: a set-piece order, or null for a player not on them; nought is no rank. */
const order = (value: unknown): number | null => {
  if (value === null || value === undefined || typeof value === "boolean") return value === true ? 1 : null
  const n = typeof value === "number" ? Math.trunc(value) : Number(String(value).trim())
  return Number.isInteger(n) && n !== 0 ? n : null
}

/** `parse_utc` of a timestamp FPL may leave null or empty. */
const when = (value: unknown) =>
  value ? parseUtc(String(value)).pipe(Effect.map(Option.some), Effect.orElseSucceed(() => Option.none<DateTime.Utc>())) : Effect.succeedNone

const Row = Schema.Record(Schema.String, Schema.Unknown)
type Row = typeof Row.Type

const RawTeam = Schema.Struct({ id: Schema.Number, short_name: Schema.String, name: Loose, code: Loose })

const RawEvent = Schema.Struct({
  id: Schema.Number,
  name: Loose,
  deadline_time: Schema.String,
  is_current: Loose,
  finished: Loose,
  average_entry_score: Loose,
})

const RawChip = Schema.Struct({ name: Loose, start_event: Loose, stop_event: Loose })

/** The bootstrap: clubs, gameweeks, chips, and every player as a row of the fields `players` reads. */
const RawBootstrap = Schema.Struct({
  teams: Schema.Array(RawTeam),
  events: Schema.Array(RawEvent),
  elements: Schema.Array(Row),
  chips: Schema.optional(Schema.NullOr(Schema.Array(RawChip))),
})
type RawBootstrap = typeof RawBootstrap.Type

const RawLeague = Schema.Struct({ id: Schema.optional(Schema.NullOr(Schema.Number)), name: Loose, entry_rank: Loose, rank_count: Loose, league_type: Loose })

const RawEntry = Schema.Struct({
  id: Schema.Number,
  name: Loose,
  player_first_name: Loose,
  player_last_name: Loose,
  summary_overall_points: Loose,
  summary_overall_rank: Loose,
  current_event: Loose,
  leagues: Schema.optional(
    Schema.NullOr(
      Schema.Struct({
        classic: Schema.optional(Schema.NullOr(Schema.Array(RawLeague))),
        h2h: Schema.optional(Schema.NullOr(Schema.Array(RawLeague))),
      }),
    ),
  ),
})

const RawPicks = Schema.Struct({
  picks: Schema.optional(Schema.NullOr(Schema.Array(Schema.Struct({ element: Schema.Number, position: Loose, multiplier: Loose, is_captain: Loose, is_vice_captain: Loose })))),
  entry_history: Schema.optional(Schema.NullOr(Row)),
  active_chip: Loose,
  automatic_subs: Schema.optional(Schema.NullOr(Schema.Array(Schema.Struct({ element_in: Loose, element_out: Loose })))),
})

const RawHistory = Schema.Struct({
  current: Schema.optional(Schema.NullOr(Schema.Array(Row))),
  chips: Schema.optional(Schema.NullOr(Schema.Array(Schema.Struct({ name: Loose, event: Loose })))),
})

const RawTransfers = Schema.NullOr(Schema.Array(Row))

const RawMatches = Schema.NullOr(Schema.Struct({ results: Schema.optional(Schema.NullOr(Schema.Array(Row))) }))

const RawStandings = Schema.NullOr(
  Schema.Struct({ standings: Schema.optional(Schema.NullOr(Schema.Struct({ results: Schema.optional(Schema.NullOr(Schema.Array(Row))) }))) }),
)

const RawFixtures = Schema.NullOr(Schema.Array(Row))

const RawLive = Schema.NullOr(
  Schema.Struct({
    elements: Schema.optional(
      Schema.NullOr(
        Schema.Array(
          Schema.Struct({
            id: Schema.optional(Schema.NullOr(Schema.Number)),
            stats: Schema.optional(Schema.NullOr(Row)),
            explain: Schema.optional(Schema.NullOr(Schema.Array(Schema.Struct({ stats: Schema.optional(Schema.NullOr(Schema.Array(Row))) })))),
          }),
        ),
      ),
    ),
  }),
)

const RawSummary = Schema.Struct({
  history: Schema.optional(Schema.NullOr(Schema.Array(Row))),
  history_past: Schema.optional(Schema.NullOr(Schema.Array(Row))),
})

// ── trims kept on disk, as Python keeps them ──────────────────────────

const pick = (row: unknown, fields: ReadonlyArray<string>) =>
  Object.fromEntries(fields.map((field) => [field, (row as Row)[field] ?? null]))

const isRow = (value: unknown): value is Row => typeof value === "object" && value !== null && !Array.isArray(value)

const KEPT_STATS = ["total_points", "minutes", "bonus", "expected_goal_involvements", "starts"]

/** `_trim_live`: a live feed cut to what `live` reads, a few numbers a player. */
export const trimLive = (data: unknown): unknown => ({
  elements: ((isRow(data) ? data["elements"] : null) as ReadonlyArray<unknown> | null ?? []).map((e) => {
    const element = isRow(e) ? e : {}
    return {
      id: element["id"] ?? null,
      stats: pick(isRow(element["stats"]) ? element["stats"] : {}, KEPT_STATS),
      explain: ((element["explain"] as ReadonlyArray<unknown> | null) ?? []).map((match) => ({
        stats: (((isRow(match) ? match["stats"] : null) as ReadonlyArray<unknown> | null) ?? []).filter(
          (s) => isRow(s) && s["identifier"] === "defensive_contribution",
        ),
      })),
    }
  }),
})

const FIXTURE_FIELDS = [
  "event",
  "team_h",
  "team_a",
  "team_h_difficulty",
  "team_a_difficulty",
  "kickoff_time",
  "started",
  "finished",
  "finished_provisional",
  "team_h_score",
  "team_a_score",
]

/** `_fixtures_kept`: a fixture list without the per-match player stats. */
export const trimFixtures = (raw: unknown): unknown =>
  ((Array.isArray(raw) ? raw : []) as ReadonlyArray<unknown>).filter(isRow).map((f) => pick(f, FIXTURE_FIELDS))

const GAME_FIELDS = [
  "round",
  "opponent_team",
  "was_home",
  "total_points",
  "minutes",
  "goals_scored",
  "assists",
  "clean_sheets",
  "goals_conceded",
  "saves",
  "bonus",
  "defensive_contribution",
  "expected_goals",
  "expected_assists",
]

/** `_summary_kept`: a player's page without its upcoming fixtures or the match fields left unread. */
export const trimSummary = (raw: unknown): unknown => {
  const data = isRow(raw) ? raw : {}
  return {
    history: (((data["history"] as ReadonlyArray<unknown> | null) ?? []) as ReadonlyArray<unknown>).map((row) => pick(row, GAME_FIELDS)),
    history_past: data["history_past"] || [],
  }
}

// ── the client ────────────────────────────────────────────────────────

/** Several players' pages, by element id, and why each that would not load did not. */
export type Summaries = JsonApiClient.Batch<number, PlayerSummary, FplFailure>

/** What a provider reads the game through: `FPLSource`. */
export interface FplSource {
  /** The gameweek being played, as the game marks it; none before the season opens. */
  readonly currentGameweek: Effect.Effect<Option.Option<Gameweek>, FplFailure>
  /** The gameweek a manager can still act on: the next deadline, or the last gameweek once none is ahead. */
  readonly upcomingGameweek: Effect.Effect<Gameweek, FplFailure>
  readonly gameweeks: Effect.Effect<ReadonlyArray<Gameweek>, FplFailure>
  /** Every player in the game, keyed by element id. */
  readonly players: Effect.Effect<ReadonlyMap<number, Player>, FplFailure>
  /** Abbreviation to the club in full. */
  readonly clubs: Effect.Effect<ReadonlyMap<string, Club>, FplFailure>
  /** Every chip the game issues this season, with the window for each. */
  readonly chips: Effect.Effect<ReadonlyArray<Chip>, FplFailure>
  readonly entry: (entryId: number) => Effect.Effect<Entry, FplFailure>
  readonly squad: (entryId: number, gameweek: number) => Effect.Effect<Squad, FplFailure>
  readonly history: (entryId: number) => Effect.Effect<ReadonlyArray<GameweekResult>, FplFailure>
  readonly chipsPlayed: (entryId: number) => Effect.Effect<ReadonlyArray<ChipPlay>, FplFailure>
  /** Every transfer this manager has made this season, newest first. */
  readonly transfers: (entryId: number) => Effect.Effect<ReadonlyArray<TransferMade>, FplFailure>
  readonly standings: (leagueId: number, isH2h: boolean) => Effect.Effect<ReadonlyArray<TableRow>, FplFailure>
  readonly h2hMatch: (leagueId: number, entryId: number, gameweek: number) => Effect.Effect<Option.Option<H2HMatch>, FplFailure>
  readonly h2hSeason: (leagueId: number, entryId: number) => Effect.Effect<ReadonlyMap<number, H2HMatch>, FplFailure>
  readonly fixtures: (gameweek: number) => Effect.Effect<ReadonlyArray<Fixture>, FplFailure>
  readonly seasonFixtures: Effect.Effect<ReadonlyArray<Fixture>, FplFailure>
  /** What every player has done in the gameweek being played. */
  readonly live: (gameweek: number) => Effect.Effect<ReadonlyMap<number, LiveStat>, FplFailure>
  /** What every player did in each of `gameweeks`, which are over; failing where any would not load. */
  readonly results: (gameweeks: ReadonlyArray<number>) => Effect.Effect<ReadonlyMap<number, ReadonlyMap<number, LiveStat>>, FplFailure>
  /** Each player's season match by match and the seasons before; `through` keeps each under the last gameweek over. */
  readonly playerSummaries: (elementIds: ReadonlyArray<number>, through?: number) => Effect.Effect<Summaries, FplFailure>
}

/** The tie this entry is in, read from its side: FPL puts an entry in slot 1 or 2 with no regard for who asks. */
const tieOf = (match: Row, entryId: number): H2HMatch | null => {
  for (const [mine, theirs] of [
    ["1", "2"],
    ["2", "1"],
  ] as const) {
    if (match[`entry_${mine}_entry`] === entryId && match[`entry_${theirs}_entry`]) {
      return {
        opponentEntry: int(match[`entry_${theirs}_entry`]),
        opponentName: str(match[`entry_${theirs}_name`]) || "Opponent",
        myPoints: int(match[`entry_${mine}_points`]),
        opponentPoints: int(match[`entry_${theirs}_points`]),
      }
    }
  }
  return null
}

/** Each player's line in a live feed, by element id. */
const liveOf = (data: typeof RawLive.Type): ReadonlyMap<number, LiveStat> => {
  const live = new Map<number, LiveStat>()
  for (const element of data?.elements ?? []) {
    if (element.id === null || element.id === undefined) continue
    const stats = element.stats ?? {}
    const explain = element.explain ?? []
    live.set(Math.trunc(element.id), {
      points: int(stats["total_points"]),
      minutes: int(stats["minutes"]),
      matches: explain.length,
      bonus: int(stats["bonus"]),
      involvements: num(stats["expected_goal_involvements"]),
      starts: int(stats["starts"]),
      defending: explain
        .flatMap((match) => match.stats ?? [])
        .filter((s) => s["identifier"] === "defensive_contribution")
        .reduce((total, s) => total + int(s["points"]), 0),
    })
  }
  return live
}

const standingsKind = (isH2h: boolean) => (isH2h ? "leagues-h2h" : "leagues-classic")

/**
 * A client over the cache and the network, its bootstrap read once: build one
 * per request, as Python builds a provider per request, so a page reads the
 * megabyte once and the next request sees a fresher copy.
 */
export const make: Effect.Effect<FplSource, never, FplCache | HttpClient.HttpClient> = Effect.gen(function* () {
  const api = yield* JsonApiClient.make<FplFailure>({
    name: "FPL",
    cache: yield* FplCache,
    error: (detail) => new FplError({ detail }),
    unavailable: (reason) => new FplUnavailableError({ reason }),
  })

  /** `schema` read off what `key` holds, a payload this client cannot read being FPL's error. */
  const read = <A, I>(key: string, schema: Schema.Codec<A, I>) => (raw: unknown) =>
    Schema.decodeUnknownEffect(schema)(raw).pipe(
      Effect.mapError((error) => new FplError({ detail: `FPL answered ${key} in a shape this client does not read: ${error.message}` })),
    )

  const cached = <A, I>(key: string, url: string, ttl: Duration.Duration, schema: Schema.Codec<A, I>, keep?: (raw: unknown) => unknown) =>
    api.cached(key, url, ttl, keep === undefined ? undefined : { keep }).pipe(Effect.flatMap(read(key, schema)))

  let held: RawBootstrap | undefined
  const bootstrap = Effect.suspend(() =>
    held !== undefined
      ? Effect.succeed(held)
      : cached("bootstrap", `${BASE_URL}/bootstrap-static/`, BOOTSTRAP_TTL, Schema.Unknown).pipe(
          Effect.flatMap((data) =>
            isRow(data) && Array.isArray(data["elements"]) && data["elements"].length > 0
              ? read("bootstrap", RawBootstrap)(data)
              : Effect.fail(new FplError({ detail: "FPL returned no player data." })),
          ),
          Effect.tap((data) => Effect.sync(() => (held = data))),
        ),
  )

  const shortNames = Effect.map(bootstrap, (data) => new Map(data.teams.map((t) => [Math.trunc(t.id), t.short_name])))

  /** The abbreviation for a club id, refusing one the bootstrap does not list. */
  const clubOf = (names: ReadonlyMap<number, string>, id: unknown) => {
    const found = typeof id === "number" || typeof id === "string" ? names.get(Math.trunc(Number(id))) : undefined
    return found === undefined
      ? Effect.fail(new FplError({ detail: `FPL named a club it does not list: ${JSON.stringify(id ?? null)}.` })).pipe(
          Effect.tapError((error) => Effect.logError(error.detail)),
        )
      : Effect.succeed(found)
  }

  const clubs = Effect.map(
    bootstrap,
    (data) => new Map(data.teams.map((t): [string, Club] => [t.short_name, { shortName: t.short_name, name: str(t.name), code: int(t.code) }])),
  )

  const gameweeks = Effect.flatMap(bootstrap, (data) =>
    Effect.forEach(data.events, (e) =>
      parseUtc(e.deadline_time).pipe(
        Effect.mapError((error) => new FplError({ detail: error.message })),
        Effect.map(
          (deadline): Gameweek => ({
            id: Math.trunc(e.id),
            name: str(e.name) || `Gameweek ${e.id}`,
            deadline,
            isCurrent: Boolean(e.is_current),
            finished: Boolean(e.finished),
            averageScore: int(e.average_entry_score),
          }),
        ),
      ),
    ),
  )

  const upcomingGameweek = Effect.gen(function* () {
    const now = yield* DateTime.now
    const all = yield* gameweeks
    const future = all.filter((gw) => DateTime.isGreaterThan(gw.deadline, now))
    const soonest = future.reduce<Gameweek | undefined>((best, gw) => (best === undefined || DateTime.isLessThan(gw.deadline, best.deadline) ? gw : best), undefined)
    if (soonest !== undefined) return soonest
    const last = all.reduce<Gameweek | undefined>((best, gw) => (best === undefined || gw.id > best.id ? gw : best), undefined)
    return last ?? (yield* new FplError({ detail: "FPL lists no gameweeks." }))
  })

  const currentGameweek = Effect.map(gameweeks, (all) => Option.fromNullishOr(all.find((gw) => gw.isCurrent)))

  let catalog: ReadonlyMap<number, Player> | undefined
  const players = Effect.suspend(() =>
    catalog !== undefined
      ? Effect.succeed(catalog)
      : Effect.gen(function* () {
          const data = yield* bootstrap
          const names = yield* shortNames
          const found = new Map<number, Player>()
          for (const e of data.elements) {
            const id = int(e["id"])
            const fullName = [e["first_name"], e["second_name"]].filter(Boolean).map(String).join(" ")
            const projections = e["price_change_projections"]
            const tonight = Array.isArray(projections)
              ? (projections as ReadonlyArray<unknown>).find((p) => isRow(p) && p["offset"] === 0 && p["projected_percent"] !== null && p["projected_percent"] !== undefined)
              : undefined
            found.set(id, {
              id,
              code: int(e["code"]),
              startCost: e["now_cost"] === null || e["now_cost"] === undefined || e["cost_change_start"] === null || e["cost_change_start"] === undefined
                ? null
                : Math.trunc(Number(e["now_cost"])) - Math.trunc(Number(e["cost_change_start"])),
              name: str(e["web_name"]) || fullName || String(id),
              fullName: fullName || str(e["web_name"]),
              position: POSITIONS[int(e["element_type"])] ?? "",
              team: yield* clubOf(names, e["team"]),
              cost: int(e["now_cost"]),
              expectedPoints: num(e["ep_next"]),
              expectedThis: num(e["ep_this"]),
              form: num(e["form"]),
              pointsPerGame: num(e["points_per_game"]),
              totalPoints: int(e["total_points"]),
              selectedBy: num(e["selected_by_percent"]),
              status: str(e["status"]) || "a",
              news: str(e["news"]),
              chanceOfPlaying: e["chance_of_playing_next_round"] === null || e["chance_of_playing_next_round"] === undefined ? null : Math.trunc(Number(e["chance_of_playing_next_round"])),
              minutes: int(e["minutes"]),
              starts: int(e["starts"]),
              goals: int(e["goals_scored"]),
              assists: int(e["assists"]),
              cleanSheets: int(e["clean_sheets"]),
              goalsConceded: int(e["goals_conceded"]),
              saves: int(e["saves"]),
              bonus: int(e["bonus"]),
              bonusPoints: int(e["bps"]),
              yellowCards: int(e["yellow_cards"]),
              redCards: int(e["red_cards"]),
              penaltiesOrder: order(e["penalties_order"]),
              cornersOrder: order(e["corners_and_indirect_freekicks_order"]),
              freekicksOrder: order(e["direct_freekicks_order"]),
              priceChange: int(e["cost_change_event"]),
              transfersIn: int(e["transfers_in_event"]),
              transfersOut: int(e["transfers_out_event"]),
              expectedGoals: num(e["expected_goals"]),
              expectedAssists: num(e["expected_assists"]),
              expectedGoalInvolvements: num(e["expected_goal_involvements"]),
              expectedGoalsConceded: num(e["expected_goals_conceded"]),
              ictIndex: num(e["ict_index"]),
              newsAdded: Option.getOrNull(yield* when(e["news_added"])),
              defensiveContribution: int(e["defensive_contribution"]),
              defensiveContributionPer90: num(e["defensive_contribution_per_90"]),
              priceProgress: num(e["price_change_percent"]),
              priceTonight: tonight === undefined ? null : num((tonight as Row)["projected_percent"]),
              priceLockedUntil: Option.getOrNull(yield* when(e["price_change_locked_until"])),
            })
          }
          catalog = found
          return found
        }),
  )

  const chips = Effect.map(bootstrap, (data) =>
    (data.chips ?? []).filter((c) => Boolean(c.name)).map((c): Chip => ({ name: str(c.name), startEvent: int(c.start_event), stopEvent: int(c.stop_event) })),
  )

  const entry = Effect.fn("FplClient.entry")(function* (entryId: number) {
    const data = yield* cached(`entry_${entryId}`, `${BASE_URL}/entry/${entryId}/`, ENTRY_TTL, Schema.Unknown)
    if (!isRow(data) || !("id" in data)) return yield* new FplError({ detail: `No FPL entry with id ${entryId}.` })
    const raw = yield* read(`entry_${entryId}`, RawEntry)(data)
    const leagues = (["classic", "h2h"] as const).flatMap((kind) =>
      (raw.leagues?.[kind] ?? []).flatMap((lg): ReadonlyArray<MiniLeague> =>
        lg.id === null || lg.id === undefined
          ? []
          : [
              {
                id: Math.trunc(lg.id),
                name: str(lg.name) || String(lg.id),
                rank: int(lg.entry_rank),
                rankCount: lg.rank_count ? int(lg.rank_count) : null,
                isPrivate: str(lg.league_type) === "x",
                isH2h: kind === "h2h",
              },
            ],
      ),
    )
    return {
      entryId: Math.trunc(raw.id),
      name: str(raw.name) || `Entry ${entryId}`,
      manager: [raw.player_first_name, raw.player_last_name].filter(Boolean).map(String).join(" "),
      overallPoints: int(raw.summary_overall_points),
      overallRank: int(raw.summary_overall_rank),
      currentEvent: int(raw.current_event),
      leagues,
    } satisfies Entry
  })

  const squad = Effect.fn("FplClient.squad")(function* (entryId: number, gameweek: number) {
    const key = `picks_${entryId}_${gameweek}`
    const data = yield* cached(key, `${BASE_URL}/entry/${entryId}/event/${gameweek}/picks/`, ENTRY_TTL, Schema.Unknown)
    const raw = isRow(data) ? yield* read(key, RawPicks)(data) : undefined
    if (raw === undefined || !raw.picks || raw.picks.length === 0) {
      return yield* new FplError({ detail: `No FPL squad for entry ${entryId} in gameweek ${gameweek}.` })
    }
    const history = raw.entry_history ?? {}
    return {
      gameweek,
      picks: raw.picks.map(
        (p): Pick => ({
          element: Math.trunc(p.element),
          position: int(p.position),
          multiplier: int(p.multiplier),
          isCaptain: Boolean(p.is_captain),
          isViceCaptain: Boolean(p.is_vice_captain),
        }),
      ),
      bank: int(history["bank"]),
      value: int(history["value"]),
      transfersMade: int(history["event_transfers"]),
      transfersCost: int(history["event_transfers_cost"]),
      pointsOnBench: int(history["points_on_bench"]),
      activeChip: str(raw.active_chip),
      automaticSubs: (raw.automatic_subs ?? [])
        .filter((sub) => sub.element_in !== null && sub.element_in !== undefined && sub.element_out !== null && sub.element_out !== undefined)
        .map((sub) => [int(sub.element_in), int(sub.element_out)] as const),
    } satisfies Squad
  })

  const historyOf = (entryId: number) =>
    cached(`history_${entryId}`, `${BASE_URL}/entry/${entryId}/history/`, HISTORY_TTL, Schema.NullOr(RawHistory)).pipe(
      Effect.map((data) => data ?? {}),
    )

  const history = (entryId: number) =>
    Effect.map(historyOf(entryId), (data) =>
      (data.current ?? [])
        .filter((row) => row["event"] !== null && row["event"] !== undefined)
        .map(
          (row): GameweekResult => ({
            event: int(row["event"]),
            points: int(row["points"]),
            transfersMade: int(row["event_transfers"]),
            transfersCost: int(row["event_transfers_cost"]),
          }),
        ),
    )

  const chipsPlayed = (entryId: number) =>
    Effect.map(historyOf(entryId), (data) =>
      (data.chips ?? []).filter((c) => Boolean(c.name)).map((c): ChipPlay => ({ name: str(c.name), event: int(c.event) })),
    )

  const transfers = (entryId: number) =>
    cached(`transfers_${entryId}`, `${BASE_URL}/entry/${entryId}/transfers/`, HISTORY_TTL, RawTransfers).pipe(
      Effect.flatMap((rows) =>
        Effect.forEach(
          (rows ?? []).filter(
            (row) =>
              row["element_in"] !== null &&
              row["element_in"] !== undefined &&
              row["element_out"] !== null &&
              row["element_out"] !== undefined &&
              row["event"] !== null &&
              row["event"] !== undefined &&
              Boolean(row["time"]),
          ),
          (row) =>
            parseUtc(String(row["time"])).pipe(
              Effect.mapError((error) => new FplError({ detail: error.message })),
              Effect.map(
                (time): TransferMade => ({
                  elementIn: int(row["element_in"]),
                  elementInCost: int(row["element_in_cost"]),
                  elementOut: int(row["element_out"]),
                  event: int(row["event"]),
                  time,
                  at: Option.getOrElse(wireOf(String(row["time"])), () => ""),
                }),
              ),
            ),
        ),
      ),
    )

  const standings = (leagueId: number, isH2h: boolean) => {
    const kind = standingsKind(isH2h)
    return cached(`standings_${kind}_${leagueId}`, `${BASE_URL}/${kind}/${leagueId}/standings/`, ENTRY_TTL, RawStandings).pipe(
      Effect.map((data) =>
        (data?.standings?.results ?? []).map(
          (row): TableRow => ({
            rank: int(row["rank"]),
            entry: int(row["entry"]),
            entryName: str(row["entry_name"]),
            manager: str(row["player_name"]),
            total: int(row["total"]),
            played: int(row["matches_played"]),
            won: int(row["matches_won"]),
            drawn: int(row["matches_drawn"]),
            lost: int(row["matches_lost"]),
            pointsFor: int(row["points_for"]),
          }),
        ),
      ),
    )
  }

  const h2hMatch = (leagueId: number, entryId: number, gameweek: number) =>
    cached(`h2h_${leagueId}_${gameweek}`, `${BASE_URL}/leagues-h2h-matches/league/${leagueId}/?event=${gameweek}`, ENTRY_TTL, RawMatches).pipe(
      Effect.map((data) => {
        for (const match of data?.results ?? []) {
          const tie = tieOf(match, entryId)
          if (tie !== null) return Option.some(tie)
        }
        return Option.none<H2HMatch>()
      }),
    )

  const h2hSeason = (leagueId: number, entryId: number) =>
    cached(`h2h_season_${leagueId}`, `${BASE_URL}/leagues-h2h-matches/league/${leagueId}/`, ENTRY_TTL, RawMatches).pipe(
      Effect.map((data) => {
        const season = new Map<number, H2HMatch>()
        for (const match of data?.results ?? []) {
          if (match["event"] === null || match["event"] === undefined) continue
          const tie = tieOf(match, entryId)
          if (tie !== null) season.set(int(match["event"]), tie)
        }
        return season as ReadonlyMap<number, H2HMatch>
      }),
    )

  const fixturesOf = (rows: ReadonlyArray<Row> | null) =>
    Effect.flatMap(shortNames, (names) =>
      Effect.forEach(rows ?? [], (f) =>
        Effect.gen(function* () {
          const kickoff = f["kickoff_time"]
            ? yield* parseUtc(String(f["kickoff_time"])).pipe(Effect.mapError((error) => new FplError({ detail: error.message })))
            : null
          return {
            event: f["event"] === null || f["event"] === undefined ? null : int(f["event"]),
            home: yield* clubOf(names, f["team_h"]),
            away: yield* clubOf(names, f["team_a"]),
            homeDifficulty: int(f["team_h_difficulty"]),
            awayDifficulty: int(f["team_a_difficulty"]),
            kickoff,
            started: Boolean(f["started"]),
            // Over once the whistle goes: `finished` waits days for the bonus to be confirmed.
            finished: Boolean(f["finished_provisional"] || f["finished"]),
            homeScore: int(f["team_h_score"]),
            awayScore: int(f["team_a_score"]),
          } satisfies Fixture
        }),
      ),
    )

  const fixtures = (gameweek: number) =>
    cached(`fixtures_${gameweek}`, `${BASE_URL}/fixtures/?event=${gameweek}`, FIXTURES_TTL, RawFixtures).pipe(Effect.flatMap(fixturesOf))

  const seasonFixtures = cached("fixtures_season", `${BASE_URL}/fixtures/`, SEASON_FIXTURES_TTL, RawFixtures, trimFixtures).pipe(
    Effect.flatMap(fixturesOf),
  )

  const live = (gameweek: number) =>
    cached(`live_${gameweek}`, `${BASE_URL}/event/${gameweek}/live/`, LIVE_TTL, RawLive).pipe(Effect.map(liveOf))

  const results = Effect.fn("FplClient.results")(function* (weeks: ReadonlyArray<number>) {
    const keys = new Map(weeks.map((week) => [week, `${RESULTS_KEY}${week}`] as const))
    const batch = JsonApiClient.rekeyed(
      yield* api.cachedMany(Object.fromEntries(weeks.map((week) => [`${RESULTS_KEY}${week}`, `${BASE_URL}/event/${week}/live/`])), RESULTS_TTL, trimLive),
      keys,
    )
    if (batch.failures.size > 0) {
      const missing = [...batch.failures.keys()].sort((a, b) => a - b).map((week) => `GW${week}`).join(", ")
      return yield* new FplError({ detail: `FPL results would not load for ${missing}.` })
    }
    const found = new Map<number, ReadonlyMap<number, LiveStat>>()
    for (const week of weeks) found.set(week, liveOf(yield* read(`${RESULTS_KEY}${week}`, RawLive)(batch.values.get(week))))
    return found as ReadonlyMap<number, ReadonlyMap<number, LiveStat>>
  })

  const playerSummaries = Effect.fn("FplClient.playerSummaries")(function* (elementIds: ReadonlyArray<number>, through?: number) {
    const names = yield* shortNames
    const [suffix, ttl] = through === undefined ? ["", PLAYER_SUMMARY_TTL] : [`_gw${through}`, SETTLED_SUMMARY_TTL]
    const keys = new Map([...new Set(elementIds)].map((pid) => [pid, `player_summary_${pid}${suffix}`] as const))
    const batch = JsonApiClient.rekeyed(
      yield* api.cachedMany(Object.fromEntries([...keys].map(([pid, key]) => [key, `${BASE_URL}/element-summary/${pid}/`])), ttl, trimSummary),
      keys,
    )
    const values = new Map<number, PlayerSummary>()
    for (const [pid, data] of batch.values) {
      const raw = yield* read(keys.get(pid) ?? "", RawSummary)(data)
      const games: Array<PlayerGame> = []
      for (const row of raw.history ?? []) {
        if (!row["round"]) continue
        games.push({
          event: int(row["round"]),
          opponent: yield* clubOf(names, row["opponent_team"]),
          home: Boolean(row["was_home"]),
          points: int(row["total_points"]),
          minutes: int(row["minutes"]),
          goals: int(row["goals_scored"]),
          assists: int(row["assists"]),
          cleanSheets: int(row["clean_sheets"]),
          goalsConceded: int(row["goals_conceded"]),
          saves: int(row["saves"]),
          bonus: int(row["bonus"]),
          defensiveContribution: int(row["defensive_contribution"]),
          expectedGoals: num(row["expected_goals"]),
          expectedAssists: num(row["expected_assists"]),
        })
      }
      const past = (raw.history_past ?? []).map(
        (row): PastSeason => ({
          season: str(row["season_name"]),
          totalPoints: int(row["total_points"]),
          minutes: int(row["minutes"]),
          starts: int(row["starts"]),
          goals: int(row["goals_scored"]),
          assists: int(row["assists"]),
          cleanSheets: int(row["clean_sheets"]),
          goalsConceded: int(row["goals_conceded"]),
          saves: int(row["saves"]),
          bonus: int(row["bonus"]),
          expectedGoals: num(row["expected_goals"]),
          expectedAssists: num(row["expected_assists"]),
          startCost: int(row["start_cost"]),
          endCost: int(row["end_cost"]),
          defensiveContribution: int(row["defensive_contribution"]),
        }),
      )
      values.set(pid, { games, past })
    }
    return { values, failures: batch.failures } satisfies Summaries
  })

  return {
    currentGameweek,
    upcomingGameweek,
    gameweeks,
    players,
    clubs,
    chips,
    entry,
    squad,
    history,
    chipsPlayed,
    transfers,
    standings,
    h2hMatch,
    h2hSeason,
    fixtures,
    seasonFixtures,
    live,
    results,
    playerSummaries,
  } satisfies FplSource
})

/**
 * The game, as the reads of one request see it. Provided per request
 * (`layer`), so each request reads the bootstrap once, as Python's client does.
 */
export class FplClient extends Context.Service<FplClient, FplSource>()("@fo/platforms/fpl/FplClient") {
  static readonly layer = Layer.effect(FplClient, make)
}
