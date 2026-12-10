import { Py } from "@fo/domain"
import type { Fpl } from "@fo/platforms"
import { bestLineup, formations, MAX_PER_CLUB, plays, type Value } from "./Rules"

/**
 * The best fifteen a Free Hit can field in one gameweek (`premier_league/freehit.py`):
 * picked whole, from everyone, inside the squad's money. For each legal
 * formation the eleven is filled best-first over the cheapest bench, then
 * downgraded while it overspends and upgraded while money is left. Only the
 * `POOL` best and the `CHEAP` cheapest of each position are weighed.
 */

/** The fifteen every squad holds, by position. */
export const SQUAD_SHAPE: ReadonlyArray<readonly [string, number]> = [
  ["GKP", 2],
  ["DEF", 5],
  ["MID", 5],
  ["FWD", 3],
]

/** Players weighed per position for the eleven, best that week first. */
export const POOL = 20
/** Players weighed per position for the bench, cheapest first. */
export const CHEAP = 4
/** Upgrades tried once the fifteen fits the money. */
export const UPGRADES = 15

type Price = (player: Fpl.Player) => number

/** Each position's `POOL` best by `value` and `CHEAP` cheapest, best first. */
const poolOf = (players: Iterable<Fpl.Player>, value: Value, price: Price): ReadonlyMap<string, ReadonlyArray<Fpl.Player>> => {
  const byPosition = new Map<string, Array<Fpl.Player>>()
  for (const p of players) byPosition.set(p.position, [...(byPosition.get(p.position) ?? []), p])
  const pool = new Map<string, ReadonlyArray<Fpl.Player>>()
  for (const [position, found] of byPosition) {
    const ranked = Py.sorted(found, (p) => [-value(p), p.id])
    const cheapest = Py.sorted(found, (p) => [price(p), -value(p), p.id]).slice(0, CHEAP)
    const chosen = new Map<number, Fpl.Player>()
    for (const p of [...ranked.slice(0, POOL), ...cheapest]) if (!chosen.has(p.id)) chosen.set(p.id, p)
    pool.set(position, Py.sorted(chosen.values(), (p) => [-value(p), p.id]))
  }
  return pool
}

/** The fifteen for one formation inside `money`; none where none fits it. */
const fifteenFor = (
  shape: Readonly<Record<string, number>>,
  pool: ReadonlyMap<string, ReadonlyArray<Fpl.Player>>,
  money: number,
  value: Value,
  price: Price,
): Array<Fpl.Player> | undefined => {
  const taken = new Set<number>()
  const clubs = new Map<string, number>()
  const take = (p: Fpl.Player) => {
    taken.add(p.id)
    clubs.set(p.team, (clubs.get(p.team) ?? 0) + 1)
  }
  const fill = (need: number, order: ReadonlyArray<Fpl.Player>) => {
    const chosen: Array<Fpl.Player> = []
    for (const p of order) {
      if (chosen.length === need) break
      if (!taken.has(p.id) && (clubs.get(p.team) ?? 0) < MAX_PER_CLUB) {
        take(p)
        chosen.push(p)
      }
    }
    return chosen.length === need ? chosen : undefined
  }
  const bench: Array<Fpl.Player> = []
  for (const [position, size] of SQUAD_SHAPE) {
    const cheapest = Py.sorted(pool.get(position) ?? [], (p) => [price(p), -value(p), p.id])
    const found = fill(size - (shape[position] ?? 0), cheapest)
    if (found === undefined) return undefined
    bench.push(...found)
  }
  const eleven: Array<Fpl.Player> = []
  for (const [position] of SQUAD_SHAPE) {
    const found = fill(shape[position] ?? 0, pool.get(position) ?? [])
    if (found === undefined) return undefined
    eleven.push(...found)
  }
  /** Each starter's replacement by somebody not taken, at his position, inside the clubs' limit. */
  const swaps = (budget: number) => {
    const found: Array<readonly [number, Fpl.Player]> = []
    eleven.forEach((s, i) => {
      for (const p of pool.get(s.position) ?? []) {
        const fits = p.team === s.team || (clubs.get(p.team) ?? 0) < MAX_PER_CLUB
        if (!taken.has(p.id) && fits && price(p) - price(s) <= budget) found.push([i, p])
      }
    })
    return found
  }
  const swap = (i: number, p: Fpl.Player) => {
    const out = eleven[i]!
    taken.delete(out.id)
    clubs.set(out.team, clubs.get(out.team)! - 1)
    take(p)
    eleven[i] = p
  }
  const spent = () => [...eleven, ...bench].reduce((total, p) => total + price(p), 0)
  while (spent() > money) {
    const cheaper = swaps(-1).filter(([i, p]) => price(eleven[i]!) > price(p))
    if (cheaper.length === 0) return undefined
    const [i, p] = Py.minBy(cheaper, ([at, incoming]) => [
      (value(eleven[at]!) - value(incoming)) / (price(eleven[at]!) - price(incoming)),
      incoming.id,
    ])!
    swap(i, p)
  }
  for (let n = 0; n < UPGRADES; n++) {
    const better = swaps(money - spent()).filter(([i, p]) => value(p) > value(eleven[i]!))
    if (better.length === 0) break
    const [i, p] = Py.maxBy(better, ([at, incoming]) => [value(incoming) - value(eleven[at]!), -incoming.id])!
    swap(i, p)
  }
  return [...eleven, ...bench]
}

/**
 * The fifteen a Free Hit fields this gameweek by `value`: the formation
 * whose eleven expects most, inside the squad's selling value and `bank`;
 * the squad itself where nothing better fits.
 */
export const bestFifteen = (
  squad: ReadonlyArray<Fpl.Player>,
  market: Iterable<Fpl.Player>,
  bank: number,
  value: Value,
  selling: ReadonlyMap<number, number>,
): ReadonlyArray<Fpl.Player> => {
  const owned = new Set(squad.map((p) => p.id))
  const price: Price = (p) => (owned.has(p.id) ? (selling.get(p.id) ?? p.cost) : p.cost)
  const money = squad.reduce((total, p) => total + price(p), 0) + bank
  const pool = poolOf([...squad, ...[...market].filter((p) => !owned.has(p.id) && plays(p))], value, price)
  let best: ReadonlyArray<Fpl.Player> = squad
  let most = bestLineup(squad, value).points
  for (const shape of formations()) {
    const found = fifteenFor(shape, pool, money, value, price)
    if (found === undefined) continue
    const points = bestLineup(found, value).points
    if (points > most) [best, most] = [found, points]
  }
  return best
}
