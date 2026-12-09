import type { DiskCache } from "@fo/platforms"
import { Duration, Effect, Option, Schema } from "effect"
import * as KeptStore from "./KeptStore"
import { IsoDate, Text } from "./Lenient"

/**
 * The app's own records of what platforms publish only as it stands now, one
 * entry a day, week or league, beside the to-do decisions: `storage/days.py`,
 * `projections.py`, `ranks.py`, `offers.py`, `reserves.py`, `starters.py`.
 * Each reads what no longer has the shape it keeps as nothing kept, as the
 * Python stores do with their `isinstance` checks.
 */

const Strings = Schema.Record(Schema.String, Text)
const Numbers = Schema.Record(Schema.String, Schema.Number)

/** A store of plain records under `prefix + key`, read as empty where nothing is kept or it no longer reads. */
const keyed = <A, I>(cache: DiskCache.DiskCache, schema: Schema.Codec<A, I>, keepFor: Duration.Duration) => {
  const store = KeptStore.make(cache, { schema, keepFor })
  return {
    read: (key: string) => KeptStore.readOrNothing(store, key),
    write: store.write,
  }
}

// ── days.py: each basketball day's record ─────────────────────────────

/** A season and its playoffs: a day is opened only within the season it is in. */
export const DAYS_KEEP_FOR = Duration.days(200)

export const STATUS = "nba-status:"
export const PREGAME = "nba-pregame:"
export const MINUTES = "nba-minutes:"
export const INJURIES = "nba-injuries"

/** One injury as ESPN's report gave it, over the days it was seen: `nba/day.Hurt`. */
export const Hurt = Schema.Struct({ injury: Schema.String, first: IsoDate, last: IsoDate, rest: Schema.optionalKey(Schema.Boolean) })
export type Hurt = typeof Hurt.Type

export const days = (cache: DiskCache.DiskCache) => {
  const strings = keyed(cache, Strings, DAYS_KEEP_FOR)
  const numbers = keyed(cache, Numbers, DAYS_KEEP_FOR)
  const injuries = keyed(cache, Schema.Record(Schema.String, Schema.Array(Hurt)), DAYS_KEEP_FOR)
  const orEmpty = <A>(found: Option.Option<Readonly<Record<string, A>>>) => Option.getOrElse(found, (): Readonly<Record<string, A>> => ({}))
  return {
    /** Every rostered player's last status seen that day, by player key. */
    statuses: (day: string) => Effect.map(strings.read(`${STATUS}${day}`), orEmpty),
    keepStatuses: (day: string, statuses: Readonly<Record<string, string>>) => strings.write(`${STATUS}${day}`, statuses),
    /** Each player's last status before his game tipped off. */
    pregame: (day: string) => Effect.map(strings.read(`${PREGAME}${day}`), orEmpty),
    keepPregame: (day: string, statuses: Readonly<Record<string, string>>) => strings.write(`${PREGAME}${day}`, statuses),
    /** The minutes the box scores gave each player once the day stood. */
    minutes: (day: string) => Effect.map(numbers.read(`${MINUTES}${day}`), orEmpty),
    keepMinutes: (day: string, minutes: Readonly<Record<string, number>>) => numbers.write(`${MINUTES}${day}`, minutes),
    /** Every injury ESPN's report was seen giving each player. */
    injuries: Effect.map(injuries.read(INJURIES), orEmpty),
    keepInjuries: (hurt: Readonly<Record<string, ReadonlyArray<Hurt>>>) =>
      injuries.write(INJURIES, Object.fromEntries(Object.entries(hurt).map(([key, rows]) => [key, rows.map((row) => ({ ...row, rest: row.rest ?? false }))]))),
  }
}

// ── projections.py: pre-game projections ──────────────────────────────

/** A season and its playoffs: a slump or a record reads no game older than the season it is in. */
export const PROJECTIONS_KEEP_FOR = Duration.days(200)

/** NFL weeks' points, by player. */
export const NFL_PREGAME = "nfl-pregame:"
/** FPL gameweeks' expected points, by player. */
export const FPL_XP = "fpl-xp:"
/** Each basketball day's projected lines, by player. */
export const NBA_PROJECTED = "nba-projected:"

/** Each period's figure a player, one competition's, under its own `prefix`: `DiskProjectionLog`. */
export const projections = (cache: DiskCache.DiskCache, prefix: string = NFL_PREGAME) => {
  const store = keyed(cache, Numbers, PROJECTIONS_KEEP_FOR)
  return {
    /** The week's projections; nothing where none were kept, which is not a week of zeroes. */
    week: (season: string, week: number) => store.read(`${prefix}${season}:${week}`),
    keep: (season: string, week: number, figures: Readonly<Record<string, number>>) => store.write(`${prefix}${season}:${week}`, figures),
  }
}

/** One game's projected line for one player, as first read before it tipped off: `nba/pregame.Kept`. */
export const ProjectedLine = Schema.Struct({
  stats: Numbers,
  // The text Python wrote, as the contract keeps every instant, so a rewrite keeps its microseconds.
  kept_at: Schema.String.annotate({ description: "When it was read: aware UTC." }),
})
export type ProjectedLine = typeof ProjectedLine.Type

/** Each day's projected line a game: `DiskGameProjectionLog`. */
export const gameProjections = (cache: DiskCache.DiskCache) => {
  const store = keyed(cache, Schema.Record(Schema.String, ProjectedLine), PROJECTIONS_KEEP_FOR)
  return {
    day: (day: string) => Effect.map(store.read(`${NBA_PROJECTED}${day}`), Option.getOrElse((): Readonly<Record<string, ProjectedLine>> => ({}))),
    keep: (day: string, kept: Readonly<Record<string, ProjectedLine>>) => store.write(`${NBA_PROJECTED}${day}`, kept),
  }
}

// ── ranks.py: each day's public signals and ESPN's report ────────────

/** A season and the one after it: a trade is priced only within its own season. */
export const RANKS_KEEP_FOR = Duration.days(365)
export const RANKS = "ranks:"
export const REPORTS = "reports:"

/** ESPN's report on one player as it stood that day: `perceived.Reported`. */
export const Reported = Schema.Struct({
  status: Schema.optionalKey(Schema.String),
  returns: Schema.optionalKey(Schema.NullOr(IsoDate)),
  note: Schema.optionalKey(Schema.String),
})
export type Reported = typeof Reported.Type

export const ranks = (cache: DiskCache.DiskCache) => {
  const signals = keyed(cache, Schema.Record(Schema.String, Schema.Array(Schema.Number)), RANKS_KEEP_FOR)
  const reports = keyed(cache, Schema.Record(Schema.String, Reported), RANKS_KEEP_FOR)
  return {
    /** The platform's own rank, the season's and the draft's, each player as read that day. */
    signals: (league: string, day: string) =>
      Effect.map(signals.read(`${RANKS}${league}:${day}`), Option.getOrElse((): Readonly<Record<string, ReadonlyArray<number>>> => ({}))),
    keep: (league: string, day: string, found: Readonly<Record<string, ReadonlyArray<number>>>) => signals.write(`${RANKS}${league}:${day}`, found),
    reports: (league: string, day: string) =>
      Effect.map(reports.read(`${REPORTS}${league}:${day}`), Option.getOrElse((): Readonly<Record<string, Reported>> => ({}))),
    keepReports: (league: string, day: string, found: Readonly<Record<string, Reported>>) => reports.write(`${REPORTS}${league}:${day}`, found),
  }
}

// ── offers.py: the trade offers seen waiting ─────────────────────────

/** A season and the one after it. */
export const OFFERS_KEEP_FOR = Duration.days(365)
export const OFFERS = "offers:"

/** Statuses kept before an offer gone was told apart by how it went: each as what it then meant. */
export const ONCE_REFUSED: Readonly<Record<string, string>> = { refused: "unknown" }

/** An offer seen waiting, and what became of it: `perceived.Offered`, as `offers.py` writes it. */
export const Offered = Schema.Struct({
  key: Schema.String,
  gives: Schema.Array(Text),
  asks: Schema.Array(Text),
  teams: Schema.Tuple([Schema.String, Schema.String]),
  day: IsoDate,
  status: Schema.String,
  last_seen: Schema.optionalKey(Schema.NullOr(IsoDate)),
  stage: Schema.optionalKey(Schema.NullOr(Schema.String)),
})
export type Offered = typeof Offered.Type

export const offers = (cache: DiskCache.DiskCache) => {
  const store = keyed(cache, Schema.Array(Offered), OFFERS_KEEP_FOR)
  return {
    offers: (league: string) =>
      Effect.map(store.read(`${OFFERS}${league}`), (found) =>
        Option.getOrElse(found, (): ReadonlyArray<Offered> => []).map((offer) => ({ ...offer, status: ONCE_REFUSED[offer.status] ?? offer.status })),
      ),
    keep: (league: string, seen: ReadonlyArray<Offered>) => store.write(`${OFFERS}${league}`, seen),
  }
}

// ── reserves.py and starters.py ───────────────────────────────────────

/** A season and its playoffs: a lineup is judged only within the season it was set in. */
export const RESERVES_KEEP_FOR = Duration.days(200)
export const RESERVES = "nfl-reserve:"

export const reserves = (cache: DiskCache.DiskCache) => {
  const store = keyed(cache, Schema.Record(Schema.String, Schema.Boolean), RESERVES_KEEP_FOR)
  return {
    /** Each of your football players held in a reserve or taxi slot that week; nothing where the week was not kept. */
    week: (league: string, week: number) => store.read(`${RESERVES}${league}:${week}`),
    keep: (league: string, week: number, reserved: Readonly<Record<string, boolean>>) => store.write(`${RESERVES}${league}:${week}`, reserved),
  }
}

/** Longer than any window a depth-chart change is reported within. */
export const STARTERS_KEEP_FOR = Duration.days(30)
export const STARTERS = "nfl-starters:"

export const starters = (cache: DiskCache.DiskCache) => {
  const store = keyed(cache, Strings, STARTERS_KEEP_FOR)
  return {
    /** Each club's depth-chart starter that day, by club. */
    day: (day: string) => store.read(`${STARTERS}${day}`),
    keep: (day: string, found: Readonly<Record<string, string>>) => store.write(`${STARTERS}${day}`, found),
  }
}
