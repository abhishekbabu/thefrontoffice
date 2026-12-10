import { Capabilities, Lists } from "@fo/application"
import { PremierLeague } from "@fo/competitions"
import { type Failure, NotConfiguredError, type PortName, type Provider } from "@fo/domain"
import { FplCache, FplClient } from "@fo/platforms"
import { ItemStateCache, Projections } from "@fo/storage"
import { Config, Context, Effect, Layer, Option } from "effect"
import { HttpClient } from "effect/http"
import { Kept } from "./Kept"

/**
 * The competitions this server answers itself, by (competition, platform):
 * `bootstrap.py`'s registry, for the entries ported so far. It is the one
 * module here that names a concrete provider, as `bootstrap.py` is Python's.
 *
 * An entry opens its provider per request, over a client built for that
 * request, as Python opens one: each page reads FPL's megabyte once, and the
 * next sees a fresher copy.
 */
export interface Entry {
  readonly competition: string
  readonly platform: string
  /** The flat key the stores and the v1 routes read: `premier-league-fpl`. */
  readonly key: string
  readonly label: string
  /** Every optional port the provider implements: here, or still in the Python app. */
  readonly offers: ReadonlySet<PortName>
  /** Whether its platform's session renews from the browser here, and syncs from it: the freshness banner's. */
  readonly renews: boolean
  readonly syncs: boolean
  /** Its provider, for one request; refused, saying what to set, without its credentials. */
  readonly open: Effect.Effect<Provider, Failure>
  /** The squad every league is played with, where one plays them all (FPL): whose untouchables hold in each. */
  readonly squad: Effect.Effect<Option.Option<string>>
}

export class Registry extends Context.Service<
  Registry,
  {
    readonly entries: ReadonlyArray<Entry>
    /** The entry for a (competition, platform), where this server has one. */
    readonly find: (competition: string, platform: string) => Option.Option<Entry>
  }
>()("@fo/server/Registry") {
  static readonly layer = Layer.effect(
    Registry,
    Effect.gen(function* () {
      const entries = [yield* premierLeague]
      return {
        entries,
        find: (competition, platform) =>
          Option.fromNullishOr(entries.find((entry) => entry.competition === competition && entry.platform === platform)),
      }
    }),
  )
}

/** The picker's flags for `entry`, from what its provider offers: `data.competition`. */
export const flagsOf = (entry: Entry) => Capabilities.flags(entry.offers)

const FPL_LABEL = "FPL (Fantasy Premier League)"

const KEY = "premier-league-fpl"

/**
 * The FPL manager whose leagues these are: `FPL_ENTRY_ID`, read per request
 * because the Python app's Settings page can change it while both run.
 */
const fplEntry = Config.option(Config.Int("FPL_ENTRY_ID")).pipe(
  Effect.orElseSucceed(() => Option.none<number>()),
  Effect.flatMap(
    Option.match({
      onNone: () => Effect.fail(NotConfiguredError.of(FPL_LABEL, "FPL_ENTRY_ID")),
      onSome: Effect.succeed,
    }),
  ),
)

const premierLeague: Effect.Effect<Entry, never, FplCache | ItemStateCache | Kept | HttpClient.HttpClient> = Effect.gen(function* () {
  const fpl = yield* FplCache
  const kept = yield* Kept
  const items = yield* ItemStateCache
  const http = yield* HttpClient.HttpClient
  const pregame = Projections.projections(items, Projections.FPL_PREFIX)
  return {
    competition: "premier-league",
    platform: "fpl",
    key: KEY,
    label: FPL_LABEL,
    offers: PremierLeague.OFFERS,
    renews: false,
    syncs: false,
    open: Effect.gen(function* () {
      const entryId = yield* fplEntry
      // Every mini-league is a table over the one squad: a mark holds in each.
      const untouchable = (leagueId: string) => Lists.untouchables(kept.untouchables, KEY, leagueId, String(entryId))
      return yield* PremierLeague.make(entryId, pregame, untouchable).pipe(Effect.provide(FplClient.layer))
    }).pipe(Effect.provideService(FplCache, fpl), Effect.provideService(HttpClient.HttpClient, http)),
    squad: fplEntry.pipe(Effect.map((id) => Option.some(String(id))), Effect.orElseSucceed(() => Option.none<string>())),
  }
})
