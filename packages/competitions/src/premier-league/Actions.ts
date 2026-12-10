import { type Action, type Deadline, Make, type MovePlayer, Py, type Stat } from "@fo/domain"
import { Fpl, Timestamps } from "@fo/platforms"
import { atTime } from "../shared/Dates"
import {
  affordableTransfers,
  bench as benchOf,
  captain as captainOf,
  chipsLeft,
  clubCounts,
  type Lineup,
  likely,
  lineupChanges,
  players,
  roomAt,
  type Roster,
  starters as startersOf,
  type Transfer,
  TRANSFER_HIT,
  transferCost,
  vice as viceOf,
} from "./Rules"
import { fixtureText } from "./Views"
import { HORIZON, type Valuation } from "./Worth"

/**
 * What an FPL gameweek asks of the manager, as a list of things to do
 * (`premier_league/actions.py`): a starter swapped for a bench player, the
 * armband, the bench reordered, transfers within the bank and the free
 * transfers, and a chip about to expire. Every item weighed on one figure, a
 * player's worth; margins keep the list to moves worth making.
 */

/** Points of worth a bench player must add over the starter he replaces, unless that starter is in trouble. */
export const LINEUP_MARGIN = 0.5
/** Points of worth the best captain must have over the one set before the armband moves. */
export const ARMBAND_MARGIN = 0.5
/** Points over the horizon a free transfer must gain. */
export const TRANSFER_MARGIN = 1.5
/** Points over the horizon a transfer beyond the free ones must gain on top of its hit. */
export const HIT_MARGIN = 2.0
/** Transfers named at once. */
export const TRANSFERS = 3
/** Hits named at once. */
export const HITS = 1
/** Gameweeks before a chip's window closes that it becomes a to-do. */
export const CHIP_NOTICE = 3

/** Which chips a double gameweek or a blank one makes the time for. */
const DOUBLE_CHIPS: ReadonlySet<string> = new Set(["bboost", "3xc", "freehit"])
const BLANK_CHIPS: ReadonlySet<string> = new Set(["freehit"])

const NO_FIGURE = "—"
/** What he adds the gameweek being decided. */
const WORTH = "Worth"
/** What a move's `Gain` is counted in: the gameweek's points. */
const POINTS = "pts"

/** What the gameweek to come is decided on: the squad, every player's worth, and what can be spent. */
export interface Plan {
  readonly roster: Roster
  readonly value: Valuation
  readonly upcoming: Fpl.Gameweek
  readonly allowance: number
  readonly selling: ReadonlyMap<number, number>
  readonly market: ReadonlyArray<Fpl.Player>
  readonly chips: ReadonlyArray<Fpl.Chip>
  readonly played: ReadonlyArray<Fpl.ChipPlay>
  /** Your players the manager marked untouchable, by element id: never sold. */
  readonly untouchable: ReadonlySet<string>
}

export const deadline = (upcoming: Fpl.Gameweek): string => `GW${upcoming.id} deadline, ${atTime(upcoming.deadline)} UTC`

/** Whether his club has no match in the gameweek being decided. */
export const blanks = (plan: Plan, player: Fpl.Player): boolean => {
  const found = plan.value.of(player)
  return found !== undefined && found.fixtures.length === 0
}

/** Why a starter will score nothing or may not play — 'blanks GW11', 'doubt 50%' — or empty when he will. */
export const trouble = (plan: Plan, player: Fpl.Player): string => {
  if (blanks(plan, player)) return `blanks GW${plan.upcoming.id}`
  if (!likely(player)) return Fpl.availability(player) || "ruled out"
  return ""
}

const one = (x: number) => Py.fixed(x, 1)

/** His worth this gameweek and over the horizon, his form, his fixture and his status; with `prices`, his price. */
export const figures = (plan: Plan, player: Fpl.Player, prices?: ReadonlyMap<number, number>): Array<Stat> => {
  const found = plan.value.of(player)
  const status = Fpl.availability(player)
  const rows = [
    Make.stat({ label: WORTH, value: found !== undefined ? one(found.week) : NO_FIGURE }),
    Make.stat({ label: `Next ${HORIZON}`, value: found !== undefined ? one(found.horizon) : NO_FIGURE }),
    Make.stat({ label: "Pts/match", value: found !== undefined && found.form !== null ? one(found.form) : NO_FIGURE }),
    Make.stat({ label: "Fixture", value: found !== undefined ? fixtureText(found.fixtures) : NO_FIGURE }),
    Make.stat({ label: "Status", value: status || "fit", tone: status ? "warning" : "neutral" }),
  ]
  if (prices !== undefined) rows.push(Make.stat({ label: "Price", value: Fpl.asMillions(prices.get(player.id) ?? player.cost) }))
  return rows
}

type Moved = readonly [side: MovePlayer["side"], held: MovePlayer["held"], player: Fpl.Player]

/** The players an item moves, each on the same rows, for reading side by side. */
export const compared = (plan: Plan, moved: ReadonlyArray<Moved>, prices?: ReadonlyMap<number, number>): Array<MovePlayer> =>
  moved.map(([side, held, player]) => ({
    side,
    player_id: String(player.id),
    name: player.name,
    position: player.position,
    team: player.team,
    held,
    figures: figures(plan, player, prices),
    as_of: null,
  }))

/** Each change from the eleven as set to the best one, where it gains enough or saves a starter in trouble. */
export const starts = (plan: Plan, best: Lineup, when: string): Array<Action> => {
  const items: Array<Action> = []
  for (const change of lineupChanges(startersOf(plan.roster), best, plan.value)) {
    const drop = change.drop
    const problem = drop !== null ? trouble(plan, drop) : ""
    if (problem === "" && change.gain < LINEUP_MARGIN) continue
    const start = change.start
    const gain = `+${one(change.gain)} pts this gameweek.`
    items.push(
      Make.action({
        kind: "lineup",
        urgency: problem !== "" ? "now" : "soon",
        title: drop !== null ? `Start ${start.name} over ${drop.name}` : `Start ${start.name}`,
        reason: drop !== null && problem !== "" ? `${drop.name}: ${problem}. ${gain}` : gain,
        when,
        player_id: String(start.id),
        replaces: drop !== null ? String(drop.id) : "",
        players: compared(plan, [["in", "bench", start], ...(drop !== null ? [["out", "starter", drop] as const] : [])]),
        gain: { value: change.gain, unit: POINTS, over: "" },
        key: `start:${start.id}:${drop !== null ? drop.id : ""}`,
      }),
    )
  }
  return items
}

/** The best captain and vice, where they are not the ones set. */
export const armband = (plan: Plan, best: Lineup, when: string): Array<Action> => {
  const { captain, vice } = best
  const current = captainOf(plan.roster)
  const currentVice = viceOf(plan.roster)
  if (captain === null) return []
  const starting = new Set(best.starters.map((p) => p.id))
  const gain = plan.value(captain) - (current !== null && starting.has(current.id) ? plan.value(current) : 0)
  const moveCaptain =
    current === null || (current.id !== captain.id && (gain >= ARMBAND_MARGIN || !likely(current) || !starting.has(current.id)))
  const moveVice =
    vice !== null && (currentVice === null || (currentVice.id !== vice.id && (!likely(currentVice) || !starting.has(currentVice.id))))
  if (!moveCaptain && !moveVice) return []
  const title = moveCaptain ? `Captain ${captain.name}${vice !== null ? `, vice ${vice.name}` : ""}` : vice !== null ? `Vice-captain ${vice.name}` : ""
  let reason = `${captain.name} ${one(plan.value(captain))} × 2 = ${one(plan.value(captain) * 2)} pts.`
  const replaced = moveCaptain && current !== null && current.id !== captain.id ? current : null
  if (replaced !== null) {
    const problem = trouble(plan, replaced)
    reason = `${reason} ${problem !== "" ? `${replaced.name}: ${problem}.` : `${replaced.name} ${one(plan.value(replaced) * 2)}.`}`
  }
  const moved: Array<Moved> = [["in", "starter", captain]]
  if (vice !== null) moved.push(["in", "starter", vice])
  if (replaced !== null) moved.push(["out", "starter", replaced])
  return [
    Make.action({
      kind: "lineup",
      urgency: current === null || !likely(current) ? "now" : "soon",
      title,
      reason,
      when,
      player_id: String(captain.id),
      players: compared(plan, moved),
      gain: moveCaptain && gain > 0 ? { value: gain, unit: POINTS, over: "" } : null,
      key: `armband:${captain.id}:${vice !== null ? vice.id : ""}`,
    }),
  ]
}

/** The first outfield substitute up the order, where the one there will not play and one behind him will. */
export const bench = (plan: Plan, moved: ReadonlySet<string>, when: string): Array<Action> => {
  const outfield = benchOf(plan.roster).filter((p) => p.position !== "GKP" && !moved.has(String(p.id)))
  if (outfield.length < 2 || trouble(plan, outfield[0]!) === "") return []
  const first = outfield[0]!
  const behind = outfield.slice(1).filter((p) => trouble(plan, p) === "")
  const up = Py.maxBy(behind, (p) => plan.value(p))
  if (up === undefined) return []
  return [
    Make.action({
      kind: "lineup",
      urgency: "soon",
      title: `Move ${up.name} to first sub, ahead of ${first.name}`,
      reason: `${first.name}: ${trouble(plan, first)}. Auto-subs come on in bench order.`,
      when,
      player_id: String(up.id),
      replaces: String(first.id),
      players: compared(plan, [
        ["in", "bench", up],
        ["out", "bench", first],
      ]),
      key: `bench:${up.id}:${first.id}`,
    }),
  ]
}

const heldAs = (plan: Plan, player: Fpl.Player): MovePlayer["held"] =>
  startersOf(plan.roster).some((p) => p.id === player.id) ? "starter" : "bench"

const transferItem = (plan: Plan, transfer: Transfer, bank: number, free: boolean, urgent: boolean, when: string): Action => {
  const { out, incoming } = transfer
  const cost = transferCost(transfer)
  const span = `GW${plan.upcoming.id}-${plan.upcoming.id + HORIZON - 1}`
  const price = cost !== 0 ? `${cost > 0 ? "Costs" : "Frees"} ${Fpl.asMillions(Math.abs(cost))}` : "No cost"
  const money = `${price}, ${Fpl.asMillions(bank)} left.`
  const hit = free ? "Free transfer." : `−${TRANSFER_HIT} hit: +${one(transfer.gain - TRANSFER_HIT)} net.`
  const problem = urgent ? trouble(plan, out) : ""
  const said = `+${one(transfer.gain)} pts over ${span}. ${hit} ${money}`
  return Make.action({
    kind: "transfer",
    urgency: urgent ? "now" : "soon",
    title: `Transfer in ${incoming.name} for ${out.name}`,
    reason: problem !== "" ? `${out.name}: ${problem}. ${said}` : said,
    when,
    player_id: String(incoming.id),
    drop: String(out.id),
    players: compared(
      plan,
      [
        ["in", "market", incoming],
        ["out", heldAs(plan, out), out],
      ],
      new Map([
        [incoming.id, incoming.cost],
        [out.id, transfer.sale],
      ]),
    ),
    gain: { value: transfer.gain - (free ? 0 : TRANSFER_HIT), unit: POINTS, over: span },
    key: `transfer:${incoming.id}:${out.id}`,
  })
}

/**
 * The transfers worth making, within the bank and the free transfers, best
 * gain over the horizon first: a starter in trouble no bench swap covers
 * first; a hit only for a player in the best eleven and clearing its cost by
 * a margin. Money and club places carry from one to the next.
 */
export const transfers = (plan: Plan, best: Lineup, fixed: ReadonlySet<string>, when: string): Array<Action> => {
  const squad = players(plan.roster)
  let bank = plan.roster.squad.bank
  const options = affordableTransfers(squad, plan.market, bank, {
    selling: plan.selling,
    limit: plan.market.length,
    value: plan.value.horizon,
    keep: plan.untouchable,
  })
  const starting = new Set(startersOf(plan.roster).map((p) => p.id))
  const eleven = new Set(best.starters.map((p) => p.id))
  const urgent = (transfer: Transfer) =>
    starting.has(transfer.out.id) && !fixed.has(String(transfer.out.id)) && trouble(plan, transfer.out) !== ""
  const ordered = Py.sorted(options, (t) => [!urgent(t), -t.gain])
  const clubs = clubCounts(squad)
  const used = new Set<number>()
  const items: Array<Action> = []
  let hits = 0
  for (const transfer of ordered) {
    if (items.length === TRANSFERS) break
    const { out, incoming } = transfer
    if (used.has(out.id) || used.has(incoming.id) || transferCost(transfer) > bank || !roomAt(clubs, incoming, out)) continue
    const free = items.length < plan.allowance
    if (transfer.gain < (free ? TRANSFER_MARGIN : TRANSFER_HIT + HIT_MARGIN)) continue
    if (!free && (hits === HITS || !eleven.has(out.id))) continue
    bank -= transferCost(transfer)
    used.add(out.id)
    used.add(incoming.id)
    clubs.set(out.team, clubs.get(out.team)! - 1)
    clubs.set(incoming.team, (clubs.get(incoming.team) ?? 0) + 1)
    if (!free) hits += 1
    items.push(transferItem(plan, transfer, bank, free, urgent(transfer), when))
  }
  return items
}

const matchCounts = (fixtures: ReadonlyArray<Fpl.Fixture>): Map<string, number> => {
  const counts = new Map<string, number>()
  for (const fixture of fixtures) for (const club of [fixture.home, fixture.away]) counts.set(club, (counts.get(club) ?? 0) + 1)
  return counts
}

/** 'GW13: double for ARS, MCI.' — the first double or blank for the squad's clubs in the chip's window it suits. */
const timing = (plan: Plan, chip: Fpl.Chip): string => {
  const clubs = Py.sorted(new Set(players(plan.roster).map((p) => p.team)), (club) => club)
  for (const [week, fixtures] of plan.value.weeks) {
    if (!Fpl.covers(chip, week)) continue
    const counts = matchCounts(fixtures)
    const doubles = clubs.filter((c) => (counts.get(c) ?? 0) > 1)
    const blanked = fixtures.length > 0 ? clubs.filter((c) => (counts.get(c) ?? 0) === 0) : []
    if (doubles.length > 0 && DOUBLE_CHIPS.has(chip.name)) return `GW${week}: double for ${doubles.join(", ")}.`
    if (blanked.length > 0 && BLANK_CHIPS.has(chip.name)) return `GW${week}: blank for ${blanked.join(", ")}.`
  }
  return ""
}

/** Each chip whose window closes within `CHIP_NOTICE` gameweeks unplayed, and when to play it where the fixtures say. */
export const chips = (plan: Plan): Array<Action> => {
  const week = plan.upcoming.id
  return chipsLeft(plan.chips, plan.played, week)
    .filter((chip) => chip.stopEvent - week < CHIP_NOTICE)
    .map((chip) => {
      const hint = timing(plan, chip)
      return Make.action({
        kind: "chip",
        urgency: chip.stopEvent === week ? "now" : "soon",
        title: `Play ${Fpl.chipLabel(chip.name)} by GW${chip.stopEvent}`,
        reason: `Lost unplayed after the GW${chip.stopEvent} deadline.${hint !== "" ? ` ${hint}` : ""}`,
        when: `GW${chip.stopEvent}`,
        key: `chip:${chip.name}:${chip.stopEvent}`,
      })
    })
}

/**
 * Every decision the gameweek asks for: the lineup first, then the armband,
 * the bench, transfers and chips, each dated by the deadline it must beat.
 */
export const build = (plan: Plan, best: Lineup): Array<Action> => {
  const when = deadline(plan.upcoming)
  const items = [...starts(plan, best, when), ...armband(plan, best, when)]
  const moved = new Set(items.flatMap((item) => [item.player_id, item.replaces].filter((pid) => pid !== "")))
  items.push(...bench(plan, moved, when))
  const fixed = new Set(items.filter((item) => item.kind === "lineup" && item.replaces !== "").map((item) => item.replaces))
  items.push(...transfers(plan, best, fixed, when))
  const lock: Deadline = { at: Timestamps.formatWire(plan.upcoming.deadline), locks: `GW${plan.upcoming.id} deadline` }
  // A chip locks with this gameweek only where this is its last; one with weeks left has no deadline yet.
  return [...items.map((item) => ({ ...item, deadline: lock })), ...chips(plan).map((chip) => (chip.urgency === "now" ? { ...chip, deadline: lock } : chip))]
}
