import {
  type ActivityRow,
  type ManagerProfile,
  type ManagerProfiles,
  type ManagerStyle,
  type MoveLog,
  type PositionBids,
  Py,
} from "@fo/domain"
import { DateTime } from "effect"

/**
 * How each manager plays, counted from the league's season of moves, and
 * what a blind bid has taken to win (`application/managers.py`). Pure
 * aggregation over the move log every competition already shows as its
 * activity, so it holds whatever the sport or platform.
 */

/** The share of the league a dealer trades at least as often as. */
export const DEALER_QUANTILE = 0.75
/** One trade is a deal, not a habit. */
export const MIN_DEALER_TRADES = 2
/** The share of past winning bids a suggested bid is set above. */
export const BEAT_SHARE = 0.7
/** Winning bids a position needs for a suggestion of its own. */
export const MIN_BIDS = 5
const SECONDS_A_DAY = 86_400

/** The nearest-rank `share` quantile of `ordered`, which is sorted and not empty: `results.quantile`. */
export const quantile = <T extends number>(ordered: ReadonlyArray<T>, share: number): T =>
  ordered[Math.max(0, Math.ceil(share * ordered.length) - 1)]!

const quantileOf = (values: ReadonlyArray<number>, q: number) => (values.length > 0 ? quantile([...values].sort((a, b) => a - b), q) : 0)

/** The teams a move gave players to, in order: one for an add, two or more for a trade. */
const receivers = (row: ActivityRow) => [...new Set(row.moves.filter((m) => m.change === "added" && m.manager).map((m) => m.manager))]

/** A player's first listed position, which his bids are grouped under. */
export const primary = (position: string): string => (position.replaceAll("/", ",").split(",")[0] ?? "").trim()

/** The least whole bid above `share` of `bids`, and the share of them it is in fact above. */
export const suggest = (bids: ReadonlyArray<number>, share = BEAT_SHARE): readonly [number, number] => {
  const ordered = [...bids].sort((a, b) => a - b)
  const bid = quantile(ordered, share) + 1
  return [bid, Py.round(ordered.filter((b) => b < bid).length / ordered.length, 2)]
}

/** Python's `statistics.median`. */
const median = (values: ReadonlyArray<number>) => {
  const ordered = [...values].sort((a, b) => a - b)
  const middle = Math.floor(ordered.length / 2)
  return ordered.length % 2 ? ordered[middle]! : (ordered[middle - 1]! + ordered[middle]!) / 2
}

/** The winning blind bids by position, most bids first; empty where no move was won with one. */
export const bidGuide = (moves: ReadonlyArray<ActivityRow>): Array<PositionBids> => {
  const byPosition = new Map<string, Array<number>>()
  for (const row of moves) {
    if (row.bid_value === null || receivers(row).length !== 1) continue
    const added = row.moves.find((m) => m.change === "added" && m.player_id)
    const position = added === undefined ? "" : primary(added.position)
    if (position) byPosition.set(position, [...(byPosition.get(position) ?? []), row.bid_value])
  }
  const everyone = [...byPosition.values()].flat()
  const guide = [...byPosition].map(([position, bids]): PositionBids => {
    const pooled = bids.length < MIN_BIDS
    const [suggested, beats] = suggest(pooled ? everyone : bids)
    return { position, bids: bids.length, median: median(bids), top: Math.max(...bids), suggested, beats, pooled }
  })
  return Py.sorted(guide, (g) => [-g.bids, g.position])
}

/** The mean days between one dated add and the next, one move adding several counting once. */
const meanGap = (rows: ReadonlyArray<ActivityRow>): number | null => {
  const instants = [...new Set(rows.flatMap((row) => (row.at === null ? [] : [DateTime.toEpochMillis(DateTime.makeUnsafe(row.at))])))].sort(
    (a, b) => a - b,
  )
  if (instants.length < 2) return null
  return Py.round((instants.at(-1)! - instants[0]!) / 1000 / SECONDS_A_DAY / (instants.length - 1), 1)
}

/** Every team's profile, most trades first, with the thresholds that styled them and the league's bids. */
export const profile = (log: MoveLog): ManagerProfiles => {
  const trades = new Map<string, number>()
  const partners = new Map<string, Map<string, number>>()
  const adds = new Map<string, Array<ActivityRow>>()
  const bump = (into: Map<string, number>, key: string) => into.set(key, (into.get(key) ?? 0) + 1)
  for (const row of log.moves) {
    const found = receivers(row)
    if (found.length > 1) {
      for (const team of found) {
        bump(trades, team)
        const theirs = partners.get(team) ?? new Map<string, number>()
        for (const other of found) if (other !== team) bump(theirs, other)
        partners.set(team, theirs)
      }
      continue
    }
    for (const team of found) {
      const added = row.moves.filter((move) => move.change === "added" && move.player_id && move.manager === team).map(() => row)
      adds.set(team, [...(adds.get(team) ?? []), ...added])
    }
  }
  const ids = new Map<string, string>()
  for (const row of log.moves) for (const m of row.moves) if (m.manager && m.team_id) ids.set(m.manager, m.team_id)
  for (const team of log.teams) if (team.team_id) ids.set(team.name, team.team_id)
  const mine = new Set(log.teams.filter((team) => team.is_mine).map((team) => team.name))
  const teams = [...new Set([...log.teams.map((team) => team.name), ...trades.keys(), ...adds.keys()])]
  const rates = new Map(teams.map((team) => [team, (adds.get(team)?.length ?? 0) / log.weeks]))
  const dealer = Math.max(MIN_DEALER_TRADES, Math.ceil(quantileOf(teams.map((t) => trades.get(t) ?? 0), DEALER_QUANTILE)))
  const streamer = quantileOf([...rates.values()], 0.5)
  const style = (team: string): ManagerStyle =>
    (trades.get(team) ?? 0) >= dealer ? "dealer" : (rates.get(team) ?? 0) > streamer ? "streamer" : "holder"
  const profiles = teams.map(
    (team): ManagerProfile => ({
      team,
      team_id: ids.get(team) ?? "",
      is_mine: mine.has(team),
      trades: trades.get(team) ?? 0,
      adds: adds.get(team)?.length ?? 0,
      adds_per_week: Py.round(rates.get(team) ?? 0, 2),
      days_between_adds: meanGap(adds.get(team) ?? []),
      style: style(team),
      // `most_common`: most trades first, ties in the order first met.
      partners: Py.sorted([...(partners.get(team) ?? new Map<string, number>())], ([, n]) => -n).map(([other, n]) => ({ team: other, trades: n })),
    }),
  )
  return {
    profiles: Py.sorted(profiles, (p) => [-p.trades, -p.adds_per_week]),
    weeks: log.weeks,
    dealer_trades: dealer,
    streamer_adds: Py.round(streamer, 2),
    beat_share: BEAT_SHARE,
    bids: bidGuide(log.moves),
  }
}
