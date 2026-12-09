import { Config, Context, Duration, Effect, Layer, Option, Schema } from "effect"
import * as DiskCache from "../DiskCache"
import * as JsonApiClient from "../Http"
import { FplError, FplUnavailableError } from "./Errors"

/**
 * The read-only Fantasy Premier League API, the slice the league's teams need:
 * `platforms/fpl/client.py`. Each read looks in the cache the Python app keeps
 * under the same key and TTL first, so it answers offline from what Python
 * fetched; a miss goes to FPL and is not stored (see `DiskCache`).
 */

const BASE_URL = "https://fantasy.premierleague.com/api"

const BOOTSTRAP_TTL = Duration.hours(6)
const ENTRY_TTL = Duration.minutes(10)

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

export interface MiniLeague {
  readonly id: number
  /** An invitational league someone created, rather than one of the game's own. */
  readonly isPrivate: boolean
  readonly isH2h: boolean
}

export interface Entry {
  readonly entryId: number
  /** Classic leagues, then head-to-head: two lists in the payload, read in that order. */
  readonly leagues: ReadonlyArray<MiniLeague>
}

export interface TableRow {
  readonly entry: number
  readonly entryName: string
  readonly manager: string
}

export interface Gameweek {
  readonly id: number
  readonly isCurrent: boolean
}

// What each payload is read as. FPL leaves fields null as readily as it omits
// them, and the Python client reads either as its default, so these do too.
const Nullish = <S extends Schema.Top>(schema: S) => Schema.optional(Schema.NullOr(schema))

const RawLeague = Schema.Struct({ id: Schema.Number, league_type: Nullish(Schema.String) })

const RawEntry = Schema.Struct({
  id: Schema.Number,
  leagues: Nullish(Schema.Struct({ classic: Nullish(Schema.Array(RawLeague)), h2h: Nullish(Schema.Array(RawLeague)) })),
})

const RawStandings = Schema.Struct({
  standings: Nullish(
    Schema.Struct({
      results: Nullish(
        Schema.Array(
          Schema.Struct({ entry: Nullish(Schema.Number), entry_name: Nullish(Schema.String), player_name: Nullish(Schema.String) }),
        ),
      ),
    }),
  ),
})

const RawBootstrap = Schema.Struct({
  events: Schema.Array(Schema.Struct({ id: Schema.Number, is_current: Nullish(Schema.Boolean) })),
  elements: Schema.Array(Schema.Unknown),
})

/** The endpoint a table is read from: the two formats are different ones entirely. */
const standingsKind = (isH2h: boolean) => (isH2h ? "leagues-h2h" : "leagues-classic")

export class FplClient extends Context.Service<
  FplClient,
  {
    readonly entry: (entryId: number) => Effect.Effect<Entry, FplError | FplUnavailableError>
    readonly standings: (leagueId: number, isH2h: boolean) => Effect.Effect<ReadonlyArray<TableRow>, FplError | FplUnavailableError>
    readonly currentGameweek: Effect.Effect<Option.Option<Gameweek>, FplError | FplUnavailableError>
  }
>()("@fo/platforms/fpl/FplClient") {
  static readonly layer = Layer.effect(
    FplClient,
    Effect.gen(function* () {
      const api = yield* JsonApiClient.make<FplError | FplUnavailableError>({
        name: "FPL",
        cache: yield* FplCache,
        error: (detail) => new FplError({ detail }),
        unavailable: (reason) => new FplUnavailableError({ reason }),
      })

      /** The payload cached under `key` within `ttl`, else fetched, read as `schema`. */
      const cached = <A, I>(key: string, url: string, ttl: Duration.Duration, schema: Schema.Codec<A, I>) =>
        api.cached(key, url, ttl).pipe(
          Effect.flatMap(Schema.decodeUnknownEffect(schema)),
          Effect.catchTag("SchemaError", (error) =>
            Effect.fail(new FplError({ detail: `FPL answered ${key} in a shape this client does not read: ${error.message}` })),
          ),
        )

      const entry = Effect.fn("FplClient.entry")(function* (entryId: number) {
        const raw = yield* cached(`entry_${entryId}`, `${BASE_URL}/entry/${entryId}/`, ENTRY_TTL, RawEntry).pipe(
          Effect.catchTag("FplError", () => Effect.fail(new FplError({ detail: `No FPL entry with id ${entryId}.` }))),
        )
        const leagues = (["classic", "h2h"] as const).flatMap((kind) =>
          (raw.leagues?.[kind] ?? []).map((league) => ({
            id: league.id,
            isPrivate: league.league_type === "x",
            isH2h: kind === "h2h",
          })),
        )
        return { entryId: raw.id, leagues } satisfies Entry
      })

      const standings = Effect.fn("FplClient.standings")(function* (leagueId: number, isH2h: boolean) {
        const kind = standingsKind(isH2h)
        const raw = yield* cached(
          `standings_${kind}_${leagueId}`,
          `${BASE_URL}/${kind}/${leagueId}/standings/`,
          ENTRY_TTL,
          RawStandings,
        )
        return (raw.standings?.results ?? []).map(
          (row): TableRow => ({ entry: row.entry ?? 0, entryName: row.entry_name ?? "", manager: row.player_name ?? "" }),
        )
      })

      const currentGameweek = Effect.gen(function* () {
        const raw = yield* cached("bootstrap", `${BASE_URL}/bootstrap-static/`, BOOTSTRAP_TTL, RawBootstrap)
        if (raw.elements.length === 0) return yield* new FplError({ detail: "FPL returned no player data." })
        const current = raw.events.find((event) => event.is_current === true)
        return Option.map(Option.fromNullishOr(current), (event): Gameweek => ({ id: event.id, isCurrent: true }))
      }).pipe(Effect.withSpan("FplClient.currentGameweek"))

      return { entry, standings, currentGameweek }
    }),
  )
}
