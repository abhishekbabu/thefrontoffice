import type { Freshness } from "./models/Freshness"
import type { MoveBudget } from "./models/Moves"
import type { LeagueRef } from "./models/League"
import type { PlayerPage } from "./models/Pages"
import type { ColumnRole, PlayerCard, PlayerRef, StatGroup } from "./models/Players"
import type { ExpectedReturn, RoleDependence, RoleTeammate } from "./models/Roles"
import type { Stat } from "./models/Values"
import type { Action } from "./models/Week"
import * as Fingerprint from "./Fingerprint"

/**
 * The models as a provider builds them: each with the defaults its Pydantic
 * model gives, and its computed fields computed, so a provider names only
 * what it knows. The wire form always carries every field, as Python's
 * `model_dump` does.
 */

/** The fields `A` has no default for, and any of the rest. */
type Fields<A, Required extends keyof A> = Pick<A, Required> & Partial<Omit<A, Required>>

/** The column holding a player's name, in every competition's table. */
export const PLAYER_COLUMN = "Player"
/** The column holding a player's position: what one position filter reads. */
export const POSITION_COLUMN = "Pos"
/** The column holding a player's club, where a table heads it so. */
export const CLUB_COLUMN = "Team"
/** The column holding a player's availability, in the platform's own words. */
export const STATUS_COLUMN = "Status"
/** The column holding where a rostered player sits in the lineup. */
export const SLOT_COLUMN = "Slot"
/** Who a player faces this week. */
export const OPPONENT_COLUMN = "Opponent"
/** A strong call on a rostered player's price. */
export const MARKET_COLUMN = "Trade"
/** `MARKET_COLUMN` while the league takes no trades. */
export const FORM_COLUMN = "Form"
/** `MARKET_COLUMN` said as form where a competition's own figure is already headed `FORM_COLUMN`. */
export const CALL_COLUMN = "Call"
/** How many games a player has left this week. */
export const GAMES_COLUMN = "G left"
/** What one game of a player is worth in the league's scoring. */
export const VALUE_COLUMN = "Value"

const ROLES: Readonly<Record<string, ColumnRole>> = {
  [PLAYER_COLUMN]: "player",
  [STATUS_COLUMN]: "status",
  [SLOT_COLUMN]: "slot",
  [OPPONENT_COLUMN]: "opponent",
  [MARKET_COLUMN]: "market",
  [FORM_COLUMN]: "market",
  [CALL_COLUMN]: "market",
  [GAMES_COLUMN]: "games",
  [VALUE_COLUMN]: "value",
}

/** `PlayerCard.roles`: the columns rendered as more than text; a Form with a number behind it is the competition's own. */
export const rolesOf = (columns: Readonly<Record<string, string>>, values: Readonly<Record<string, number>>) =>
  Object.fromEntries(
    Object.keys(columns).flatMap((column): Array<[string, ColumnRole]> => {
      const role = ROLES[column]
      return role === undefined || (column === FORM_COLUMN && column in values) ? [] : [[column, role]]
    }),
  )

/** A player as a row in a roster table. */
export const playerCard = (fields: Fields<PlayerCard, "player_id" | "club">): PlayerCard => {
  const columns = fields.columns ?? {}
  const values = fields.values ?? {}
  return {
    player_id: fields.player_id,
    club: fields.club,
    columns,
    values,
    ruled_out: fields.ruled_out ?? false,
    notes: fields.notes ?? {},
    tones: fields.tones ?? {},
    lineup: fields.lineup ?? null,
    folded: fields.folded ?? [],
    folded_over: fields.folded_over ?? "",
    expected_return: fields.expected_return ?? null,
    market: fields.market ?? null,
    dependence: fields.dependence ?? null,
    dependences: fields.dependences ?? [],
    pickup: fields.pickup ?? null,
    claim: fields.claim ?? null,
    this_week: fields.this_week ?? null,
    standing: fields.standing ?? {},
    helps: fields.helps ?? [],
    as_of: fields.as_of ?? null,
    range: fields.range ?? null,
    roles: rolesOf(columns, values),
  }
}

/** One headline figure. */
export const stat = (fields: Fields<Stat, "label" | "value">): Stat => ({
  label: fields.label,
  value: fields.value,
  tone: fields.tone ?? "neutral",
  url: fields.url ?? "",
  better: fields.better ?? null,
  hint: fields.hint ?? "",
})

/** A handful of related figures under a heading. */
export const statGroup = (fields: Fields<StatGroup, "title">): StatGroup => ({
  title: fields.title,
  stats: fields.stats ?? [],
  note: fields.note ?? "",
  tab: fields.tab ?? "",
})

/** A hurt player's estimated return. */
export const expectedReturn = (fields: Fields<ExpectedReturn, "firm" | "source">): ExpectedReturn => ({
  day: fields.day ?? null,
  firm: fields.firm,
  source: fields.source,
  status: fields.status ?? "",
  word: fields.word ?? "",
  as_of: fields.as_of ?? null,
  url: fields.url ?? "",
})

/** A teammate a player's role hangs on. */
export const roleTeammate = (fields: Fields<RoleTeammate, "name">): RoleTeammate => ({
  name: fields.name,
  player_id: fields.player_id ?? "",
  position: fields.position ?? "",
  status: fields.status ?? "",
  expected_return: fields.expected_return ?? null,
})

/** How a player's numbers move with teammates. */
export const roleDependence = (
  fields: Fields<RoleDependence, "direction" | "teammates" | "back" | "measure" | "label" | "figures">,
): RoleDependence => ({
  direction: fields.direction,
  teammates: fields.teammates,
  back: fields.back,
  measure: fields.measure,
  without: fields.without ?? null,
  games: fields.games ?? 0,
  alongside: fields.alongside ?? null,
  alongside_games: fields.alongside_games ?? 0,
  label: fields.label,
  figures: fields.figures,
  tone: fields.tone ?? "neutral",
})

/** A player found by name. */
export const playerRef = (fields: PlayerRef): PlayerRef => ({ ...fields })

/** A league the user is in. */
export const leagueRef = (fields: Fields<LeagueRef, "league_id" | "name">): LeagueRef => ({
  league_id: fields.league_id,
  name: fields.name,
  detail: fields.detail ?? "",
  url: fields.url ?? "",
  public: fields.public ?? false,
})

/** How current one league's reads are. */
export const freshness = (fields: Fields<Freshness, "session">): Freshness => ({
  session: fields.session,
  as_of: fields.as_of ?? null,
  synced_at: fields.synced_at ?? null,
  stale: fields.stale ?? 0,
  stale_reads: fields.stale_reads ?? [],
  sync_due: fields.sync_due ?? false,
  renews: fields.renews ?? false,
  syncs: fields.syncs ?? false,
})

/** What a league rations adding a player by, with its label and tone computed as `MoveBudget`'s are. */
export const moveBudget = (
  fields: Pick<MoveBudget, "kind" | "amount"> & Partial<Pick<MoveBudget, "limit" | "hit" | "chip" | "chips">>,
): MoveBudget => {
  const limit = fields.limit ?? null
  const hit = fields.hit ?? 0
  const chip = fields.chip ?? null
  const chips = fields.chips ?? []
  const { kind, amount } = fields
  const label =
    kind === "adds"
      ? limit !== null
        ? `${amount} of ${limit} adds left`
        : `${amount} adds left`
      : kind === "faab"
        ? `$${amount} FAAB`
        : kind === "priority"
          ? `Waiver #${amount}`
          : kind === "transfers"
            ? chip
              ? `${chip}: unlimited FT`
              : `${amount} FT${hit ? `, next −${hit}` : ""}`
            : `Chips: ${chips.join(", ")}`
  const tone = chip ? "good" : kind !== "priority" && amount <= 0 ? "warning" : "neutral"
  return { kind, amount, limit, hit, chip, chips: [...chips], label, tone }
}

/** One window onto a player list. */
export const playerPage = (fields: Fields<PlayerPage, "players" | "total" | "offset" | "limit">): PlayerPage => ({
  players: fields.players,
  total: fields.total,
  offset: fields.offset,
  limit: fields.limit,
  positions: fields.positions ?? [],
  views: fields.views ?? [],
  hints: fields.hints ?? {},
  budget: fields.budget ?? [],
  watchable: fields.watchable ?? false,
  picks: fields.picks ?? [],
  punted: fields.punted ?? [],
})

/** A to-do item, its fingerprint computed from what it says, as Python's computed field is. */
export const action = (fields: Fields<Action, "kind" | "urgency" | "title" | "reason">): Action =>
  Fingerprint.stamped({
    key: "",
    when: "",
    deadline: null,
    player_id: "",
    replaces: "",
    drop: "",
    pickup: null,
    claim: null,
    win_change: null,
    swings: [],
    costs: [],
    day: null,
    evidence: [],
    players: [],
    verdict: null,
    stale: false,
    mark: { hidden: null, snoozed_until: null, resurfaced: false },
    gain: null,
    ranges: null,
    chance: null,
    fingerprint: "",
    ...fields,
  })
