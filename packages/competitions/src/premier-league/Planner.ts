import { Make, type MoveBudget, Planning, Py } from "@fo/domain"
import { Fpl } from "@fo/platforms"
import { type Plan, TRANSFER_MARGIN } from "./Actions"
import { bestFifteen } from "./FreeHit"
import {
  affordableTransfers,
  bestLineup,
  chipsLeft,
  clubCounts,
  type Lineup,
  MAX_FREE_TRANSFERS,
  MAX_PER_CLUB,
  players,
  type Transfer,
  transferCost,
  type Value,
} from "./Rules"
import type { Valuation } from "./Worth"

/**
 * What the multi-gameweek planner is handed for an FPL squad
 * (`premier_league/planner.py`): the valuation's own horizon, each
 * gameweek's base the best eleven of the squad as it stands, the to-do
 * list's transfers that clear its margin, and the chips left, scored jointly
 * (`squads`): the eleven re-picked with every transfer made, a chip valued on
 * that squad, a Free Hit fielding the week's best affordable fifteen.
 */

/** Transfers handed to the search. */
export const CANDIDATES = 12

/** Chips worth points of their own in a gameweek, by what they add. */
export const BOOSTS: Readonly<Record<string, string>> = { bboost: "bench", "3xc": "captain", freehit: "fifteen" }

/** Chips whose worth is in the transfers they free. */
export const FREES: ReadonlySet<string> = new Set(["wildcard"])

/** His worth `ahead` gameweeks past the one decided, nought where he has none. */
export const inWeek =
  (valuation: Valuation, ahead: number): Value =>
  (player) => {
    const found = valuation.of(player)
    return found !== undefined && ahead < found.weeks.length ? found.weeks[ahead]! : 0
  }

/** What a chip adds to a best eleven: its bench, or its captain once more; nothing for any other. */
const added = (best: Lineup, value: Value, what: string): number => {
  if (what === "bench") return Py.sum(best.bench.map(value))
  if (what === "captain" && best.captain !== null) return value(best.captain)
  return 0
}

/** What each gameweek expects with transfers made together and a chip played (`Squads`). */
export const squads = (
  squad: ReadonlyArray<Fpl.Player>,
  values: ReadonlyArray<Value>,
  transfers: ReadonlyMap<string, Transfer>,
  chips: ReadonlyMap<string, string>,
  fifteens: ReadonlyArray<number>,
): Planning.Lineups => ({
  expected: (k, moves, boost) => {
    const what = chips.get(boost) ?? ""
    if (what === "fifteen") return fifteens[k]!
    const incoming = new Map<number, Fpl.Player>()
    for (const id of moves) {
      const t = transfers.get(id)
      if (t !== undefined) incoming.set(t.out.id, t.incoming)
    }
    const value = values[k]!
    const best = bestLineup(
      squad.map((p) => incoming.get(p.id) ?? p),
      value,
    )
    return best.points + added(best, value, what)
  },
})

/** The to-do list's transfers, each with what the best eleven gains by it alone in every gameweek. */
export const transfers = (
  plan: Plan,
  values: ReadonlyArray<Value>,
  base: ReadonlyArray<number>,
): Array<readonly [Planning.CandidateMove, Transfer]> => {
  const squad = players(plan.roster)
  const options = affordableTransfers(squad, plan.market, plan.roster.squad.bank, {
    selling: plan.selling,
    limit: CANDIDATES,
    value: plan.value.horizon,
    keep: plan.untouchable,
  })
  return options.flatMap((transfer) => {
    const swapped = squad.map((p) => (p.id === transfer.out.id ? transfer.incoming : p))
    const gains = values.map((value, i) => Py.round(bestLineup(swapped, value).points - base[i]!, 2))
    if (Py.sum(gains) < TRANSFER_MARGIN) return []
    const { out, incoming } = transfer
    const move: Planning.CandidateMove = {
      move_id: `${incoming.id}:${out.id}`,
      title: `${incoming.name} for ${out.name}`,
      add_id: String(incoming.id),
      add_name: incoming.name,
      drop_id: String(out.id),
      drop_name: out.name,
      gains,
      cost: transferCost(transfer),
      joins: incoming.team,
      leaves: out.team,
    }
    return [[move, transfer] as const]
  })
}

/** What a chip adds to the squad as it stands: its bench, its captain once more, or the Free Hit's fifteen over it. */
const alone = (squad: ReadonlyArray<Fpl.Player>, value: Value, base: number, fifteen: number, what: string): number =>
  what === "fifteen" ? fifteen - base : added(bestLineup(squad, value), value, what)

/**
 * Each chip issued that is left in any gameweek of the horizon, with the
 * gameweeks it can go on and what it adds in each on the squad as it stands;
 * one issued in both halves is two. A chip already played on the first
 * gameweek (`active`) is the search's to place there, not one to offer.
 */
export const boosts = (
  plan: Plan,
  weeks: ReadonlyArray<number>,
  values: ReadonlyArray<Value>,
  base: ReadonlyArray<number>,
  fifteens: ReadonlyArray<number>,
  active: string | null,
): Array<readonly [Planning.Boost, string]> => {
  const squad = players(plan.roster)
  const found = new Map<Fpl.Chip, { boost: Planning.Boost; periods: Array<number> }>()
  weeks.forEach((week, i) => {
    for (const chip of chipsLeft(plan.chips, plan.played, week)) {
      if ((i === 0 && active) || (!(chip.name in BOOSTS) && !FREES.has(chip.name))) continue
      let entry = found.get(chip)
      if (entry === undefined) {
        const what = BOOSTS[chip.name] ?? ""
        const periods: Array<number> = []
        entry = {
          periods,
          boost: Planning.boost({
            name: Fpl.chipLabel(chip.name),
            key: `${chip.name}:${chip.startEvent}-${chip.stopEvent}`,
            periods,
            // Every gameweek's, its window's or not: the others are what its week is measured against.
            gains: what !== "" ? values.map((v, j) => Py.round(alone(squad, v, base[j]!, fifteens[j]!, what), 2)) : [],
            frees_moves: FREES.has(chip.name),
            rebuilds: what === "fifteen",
            later: Math.max(0, chip.stopEvent - weeks[weeks.length - 1]!),
          }),
        }
        found.set(chip, entry)
      }
      entry.periods.push(week)
    }
  })
  return [...found].map(([chip, { boost }]) => [boost, chip.name] as const)
}

/**
 * The gameweeks of the horizon, the transfers worth making and the chips
 * left, with the squads that score them together; no gameweeks once the
 * season is `over`.
 */
export const inputs = (plan: Plan, budget: ReadonlyArray<MoveBudget>, over: boolean): Planning.PlanInputs => {
  const allowance = budget.find((b) => b.kind === "transfers") ?? Make.moveBudget({ kind: "transfers", amount: 1, hit: 4 })
  const shared = { allowance, renewal: { per_period: 1, cap: MAX_FREE_TRANSFERS, rolls: true }, budget }
  if (over) return Planning.planInputs(shared)
  const bank = plan.roster.squad.bank
  const found = Py.sorted(plan.value.weeks.keys(), (week) => week)
  const weeks = found.length > 0 ? found : [plan.upcoming.id]
  const values = weeks.map((_, i) => inWeek(plan.value, i))
  const squad = players(plan.roster)
  const base = values.map((value) => bestLineup(squad, value).points)
  const offered = transfers(plan, values, base)
  const fifteens = values.map((value) => bestLineup(bestFifteen(squad, plan.market, bank, value, plan.selling), value).points)
  const chips = boosts(plan, weeks, values, base, fifteens, allowance.chip)
  return Planning.planInputs({
    ...shared,
    periods: weeks.map((week, i) => ({ period: week, label: `GW${week}`, base: base[i]! })),
    candidates: offered.map(([move]) => move),
    boosts: chips.map(([boost]) => boost),
    funds: bank,
    funds_label: Fpl.asMillions(bank),
    room: Object.fromEntries([...clubCounts(squad)].map(([club, count]) => [club, MAX_PER_CLUB - count])),
    lineups: squads(
      squad,
      values,
      new Map(offered.map(([move, transfer]) => [move.move_id, transfer] as const)),
      new Map(chips.flatMap(([boost, name]) => (name in BOOSTS ? [[Planning.boostId(boost), BOOSTS[name]!] as const] : []))),
      fifteens,
    ),
  })
}
