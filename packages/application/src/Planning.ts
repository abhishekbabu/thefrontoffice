/**
 * The moves worth making over the periods ahead, searched as a whole rather
 * than one period at a time (`application/planning.py`): a beam search,
 * period by period, every plan kept so far extended by each set of moves the
 * allowance and the money allow, with or without each boost it can play, and
 * only the `BEAM` best kept for the next period. Sums are Python's (`Py.sum`),
 * sorts stable, and every set is kept in the order Python's dicts keep it, so
 * the plan chosen is the one the Python app chooses.
 */
import { type MovePlan, Planning, type PlanMove, type PlanOption, type PlanStep, Py, Stats } from "@fo/domain"

type Boost = Planning.Boost
type CandidateMove = Planning.CandidateMove
type PlanInputs = Planning.PlanInputs

/** Plans kept from one period to the next. */
export const BEAM = 40
/** Moves tried in a period, those worth most from it on. */
export const SHORTLIST = 8
/** Sets of moves scored jointly per plan, boost and period. */
export const RESCORED = 16
/** Moves made in one period, a boost freeing them included. */
export const MOST_MOVES = 3
/** Moves past the free ones in one period. */
export const HITS = 1
/** Runners-up shown beside the best plan. */
export const ALTERNATIVES = 2
/** Median absolute deviations to a standard deviation, for normally spread values. */
export const MAD_SCALE = 1.4826

/** What period `k` gains over its base with the moves held and the boost played. */
type Score = (k: number, held: ReadonlySet<string>, boost: string) => number

interface Step {
  readonly moves: ReadonlyArray<CandidateMove>
  readonly free: number
  readonly hits: number
  readonly boost: Boost | null
  /** What the period gains over its base with the plan as made so far, the boost included, hits not taken off. */
  readonly gained: number
}

interface Plan {
  readonly free: number
  readonly funds: number | null
  readonly room: ReadonlyArray<readonly [string, number]>
  readonly made: ReadonlySet<string>
  readonly players: ReadonlySet<string>
  readonly boosts: ReadonlySet<string>
  /** What the periods behind it gained, hits off. */
  readonly past: number
  /** `past`, and what the periods ahead gain with its moves held and nothing more. */
  readonly value: number
  readonly steps: ReadonlyArray<Step>
}

/** A set of ids as a key: Python's frozensets compare by members, not order. */
const setKey = (ids: ReadonlySet<string>) => Py.sorted(ids, (id) => id).join("\u0000")

/** What the periods after a plan depend on: two plans alike in it differ only by what they gained so far. */
const planKey = (plan: Plan) =>
  JSON.stringify([plan.free, plan.funds, plan.room, setKey(plan.made), setKey(plan.boosts)])

const gainsFrom = (move: CandidateMove, k: number) => Py.sum(move.gains.slice(k))

/** 'GW15–18': the first period's label to the last's number; the one label for a single period. */
export const span = (periods: ReadonlyArray<Planning.PlanPeriod>): string => {
  const first = periods[0]!
  const last = periods[periods.length - 1]!
  if (first === last) return first.label
  const number = String(first.period)
  const prefix = first.label.endsWith(number) ? first.label.slice(0, first.label.length - number.length) : first.label
  return `${first.label}–${last.label.startsWith(prefix) ? last.label.slice(prefix.length) : last.label}`
}

/**
 * The most a boost with `later` periods left past the plan may add in one of
 * its periods and still be kept: the best of `later` ordinary weeks, read
 * robustly off the plan's own (`added`): their median, and the normal's
 * highest of `later` draws (Blom) at 1.4826 median absolute deviations a spread.
 */
export const threshold = (added: ReadonlyArray<number>, later: number): number => {
  if (added.length < 2) return Infinity
  const middle = Stats.median(added)
  const spread = MAD_SCALE * Stats.median(added.map((a) => Math.abs(a - middle)))
  return middle + spread * Stats.invCdf((later - 0.375) / (later + 0.25))
}

/** What freeing period `k`'s moves is worth, one at a time: the `MOST_MOVES` worth most from it on. */
const alone = (candidates: ReadonlyArray<CandidateMove>, k: number): number => {
  const worth = Py.sorted(
    candidates.map((m) => Math.max(0, gainsFrom(m, k))),
    (w) => w,
    true,
  )
  return Py.sum(worth.slice(0, MOST_MOVES))
}

/** What `boost` must add in a period to be played there, with `made` held. */
const least = (inputs: PlanInputs, score: Score, boost: Boost, made: ReadonlySet<string>): number => {
  if (boost.later <= 0) return 0
  const weeks = inputs.periods.map((_, k) => k)
  if (boost.frees_moves && boost.gains.length === 0) return threshold(weeks.map((k) => alone(inputs.candidates, k)), boost.later)
  const id = Planning.boostId(boost)
  return threshold(
    weeks.map((k) => score(k, made, id) - score(k, made, "")),
    boost.later,
  )
}

/** What each period gains with a set of moves held and a boost played, remembered. */
const scorer = (inputs: PlanInputs): Score => {
  const known = new Map<string, number>()
  const boosts = new Map(inputs.boosts.map((b) => [Planning.boostId(b), b] as const))
  const gains = new Map(inputs.candidates.map((m) => [m.move_id, m.gains] as const))
  const additive = (k: number, held: ReadonlySet<string>, boost: string) => {
    const played = boosts.get(boost)
    if (played !== undefined && played.rebuilds) return played.gains[k]!
    const moved = Py.sum(Py.sorted(held, (id) => id).flatMap((id) => (gains.has(id) ? [gains.get(id)![k]!] : [])))
    return moved + (played !== undefined && k < played.gains.length ? played.gains[k]! : 0)
  }
  return (k, held, boost) => {
    const key = `${k}\u0001${setKey(held)}\u0001${boost}`
    let found = known.get(key)
    if (found === undefined) {
      found = inputs.lineups === null ? additive(k, held, boost) : inputs.lineups.expected(k, held, boost) - inputs.periods[k]!.base
      known.set(key, found)
    }
    return found
  }
}

/** `plan` ranked on its periods from `k` on gaining what its moves held add, and nothing more. */
const withValue = (plan: Plan, score: Score, periods: number, k: number): Plan => {
  const ahead: Array<number> = []
  for (let j = k; j < periods; j++) ahead.push(score(j, plan.made, ""))
  return { ...plan, value: plan.past + Py.sum(ahead) }
}

/** Most gained first; of two alike, the one making fewer moves. */
const rank = (plan: Plan): Array<number> => [-Py.round(plan.value, 6), plan.steps.reduce((n, s) => n + s.moves.length, 0)]

/** What a period can be played with: none, or each boost left that covers it; a chip already played on the first is its only one. */
const boostsFor = (inputs: PlanInputs, plan: Plan, k: number, offered: boolean): Array<Boost | null> => {
  if (k === 0 && inputs.allowance.chip) {
    return [Planning.boost({ name: inputs.allowance.chip, periods: [inputs.periods[0]!.period], frees_moves: true })]
  }
  const period = inputs.periods[k]!.period
  return [null, ...(offered ? inputs.boosts.filter((b) => !plan.boosts.has(Planning.boostId(b)) && b.periods.includes(period)) : [])]
}

/** The `SHORTLIST` moves still open to `plan` worth most from period `k` on, one at a time. */
const shortlist = (candidates: ReadonlyArray<CandidateMove>, plan: Plan, k: number): Array<CandidateMove> =>
  Py.sorted(
    candidates.filter((m) => !plan.made.has(m.move_id) && !plan.players.has(m.add_id) && !plan.players.has(m.drop_id) && gainsFrom(m, k) > 0),
    (m) => [-gainsFrom(m, k), m.move_id],
  ).slice(0, SHORTLIST)

/** The money and the room left once `moves` are made together; none where they clash, overspend or overfill. */
const madeTogether = (plan: Plan, moves: ReadonlyArray<CandidateMove>) => {
  const ids = moves.flatMap((m) => [m.add_id, m.drop_id])
  if (new Set(ids).size !== ids.length) return undefined
  const cost = moves.reduce((total, m) => total + m.cost, 0)
  if (plan.funds !== null && cost > plan.funds) return undefined
  const room = new Map(plan.room)
  for (const m of moves) {
    if (m.joins !== "" && m.joins !== m.leaves && room.has(m.joins)) {
      room.set(m.joins, room.get(m.joins)! - 1)
      if (room.get(m.joins)! < 0) return undefined
    }
    if (m.leaves !== "" && m.joins !== m.leaves && room.has(m.leaves)) room.set(m.leaves, room.get(m.leaves)! + 1)
  }
  return [plan.funds === null ? null : plan.funds - cost, Py.sorted(room, ([club]) => club)] as const
}

/** Free moves going into the next period, after `used` of `free` in this one. */
const renewed = (inputs: PlanInputs, free: number, used: number): number => {
  const renewal = inputs.renewal
  if (!renewal.rolls) return renewal.per_period
  const banked = Math.max(0, free - used) + renewal.per_period
  return renewal.cap === null ? banked : Math.min(renewal.cap, banked)
}

/** Every subset of `pool` of size `n`, in `itertools.combinations` order. */
const combinations = <A>(pool: ReadonlyArray<A>, n: number): Array<Array<A>> => {
  if (n === 0) return [[]]
  const found: Array<Array<A>> = []
  pool.forEach((item, i) => {
    for (const rest of combinations(pool.slice(i + 1), n - 1)) found.push([item, ...rest])
  })
  return found
}

/** `plan` carried through period `k` by each set of moves it can make there, with `boost` played. */
const extend = (inputs: PlanInputs, score: Score, plan: Plan, k: number, boost: Boost | null, most: number | null): Array<Plan> => {
  const freed = boost !== null && (boost.frees_moves || boost.rebuilds)
  const hit = inputs.allowance.hit
  let limit = freed ? MOST_MOVES : Math.min(MOST_MOVES, plan.free + (hit > 0 ? HITS : 0))
  if (boost !== null && boost.rebuilds) limit = 0
  if (most !== null) limit = Math.min(limit, most)
  const pool = shortlist(inputs.candidates, plan, k)
  let sets: Array<ReadonlyArray<CandidateMove>> = []
  for (let n = 0; n <= Math.min(limit, pool.length); n++) {
    for (const moves of combinations(pool, n)) if (madeTogether(plan, moves) !== undefined) sets.push(moves)
  }
  sets = Py.sorted(sets, (moves) => -Py.sum(moves.map((m) => gainsFrom(m, k)))).slice(0, RESCORED)
  if (!sets.some((moves) => moves.length === 0)) sets.push([])
  const periods = inputs.periods.length
  const name = boost !== null ? Planning.boostId(boost) : ""
  const found: Array<Plan> = []
  for (const moves of sets) {
    const [funds, room] = madeTogether(plan, moves) ?? [plan.funds, plan.room]
    const n = moves.length
    const hits = freed ? 0 : Math.max(0, n - plan.free) * hit
    const made = new Set([...plan.made, ...moves.map((m) => m.move_id)])
    const gained = score(k, made, name)
    let next: Plan = {
      free: freed ? plan.free : renewed(inputs, plan.free, n),
      funds,
      room,
      made,
      players: new Set([...plan.players, ...moves.flatMap((m) => [m.add_id, m.drop_id])]),
      boosts: boost !== null ? new Set([...plan.boosts, name]) : plan.boosts,
      past: plan.past + gained - hits,
      value: 0,
      steps: [...plan.steps, { moves, free: plan.free, hits, boost, gained }],
    }
    next = withValue(next, score, periods, k + 1)
    if (boost !== null) {
      // What the boost itself earns: over doing nothing this period where it frees the moves, over the same moves otherwise.
      const added = freed && !boost.rebuilds ? next.value - plan.value : gained - score(k, made, "")
      // A chip already played on the first period is not one offered: it is played.
      const offered = inputs.boosts.includes(boost)
      if (offered && added <= least(inputs, score, boost, made)) continue
    }
    found.push(next)
  }
  return found
}

/** Every plan the beam kept to the last period, best first; with `nowOnly`, moves only in the first. */
const search = (inputs: PlanInputs, score: Score, boosts: boolean, nowOnly: boolean): Array<Plan> => {
  const periods = inputs.periods.length
  const start = withValue(
    {
      free: inputs.allowance.amount,
      funds: inputs.funds,
      room: Py.sorted(Object.entries(inputs.room), ([club]) => club),
      made: new Set(),
      players: new Set(),
      boosts: new Set(),
      past: 0,
      value: 0,
      steps: [],
    },
    score,
    periods,
    0,
  )
  let beam: Array<Plan> = [start]
  for (let k = 0; k < periods; k++) {
    const kept = new Map<string, Plan>()
    for (const plan of beam) {
      for (const boost of boostsFor(inputs, plan, k, boosts)) {
        for (const next of extend(inputs, score, plan, k, boost, nowOnly && k > 0 ? 0 : null)) {
          const key = planKey(next)
          const known = kept.get(key)
          if (known === undefined || next.value > known.value) kept.set(key, next)
        }
      }
    }
    beam = Py.sorted(kept.values(), rank).slice(0, BEAM)
  }
  return beam
}

const signature = (plan: Plan) => JSON.stringify(plan.steps.map((s) => [s.moves.map((m) => m.move_id), s.boost !== null ? Planning.boostId(s.boost) : ""]))

/** A plan as the page reads it: each period's moves, allowance, boost and what it expects with them. */
const option = (plan: Plan, inputs: PlanInputs): PlanOption => ({
  steps: inputs.periods.map((period, i): PlanStep => {
    const step = plan.steps[i]!
    return {
      period: period.period,
      label: period.label,
      moves: step.moves.map((m): PlanMove => ({
        move_id: m.move_id,
        title: m.title,
        add_id: m.add_id,
        add_name: m.add_name,
        drop_id: m.drop_id,
        drop_name: m.drop_name,
      })),
      free: step.free,
      hits: step.hits,
      boost: step.boost !== null ? step.boost.name : "",
      expected: Py.round(period.base + step.gained - step.hits, 1),
      rolled: step.moves.length === 0 && step.free > 0 && step.boost === null && inputs.renewal.rolls,
    }
  }),
  gain: Py.round(plan.past, 1),
})

/** The best schedule of moves and boosts over `inputs.periods`, making every move now, and the runners-up: `plan_moves`. */
export const planMoves = (inputs: PlanInputs): MovePlan => {
  const plan: MovePlan = {
    span: "",
    best: { steps: [], gain: 0 },
    now: null,
    alternatives: [],
    budget: inputs.budget,
    allowance: inputs.allowance,
    unit: inputs.unit,
    funds: inputs.funds_label,
  }
  if (inputs.periods.length === 0) return plan
  const score = scorer(inputs)
  const [best, ...rest] = search(inputs, score, true, false) as [Plan, ...Array<Plan>]
  const now = search(inputs, score, false, true)[0]!
  const seen = new Set([signature(best)])
  const alternatives: Array<PlanOption> = []
  for (const each of rest) {
    if (alternatives.length === ALTERNATIVES || each.value <= 0) break
    const sig = signature(each)
    if (!seen.has(sig)) {
      seen.add(sig)
      alternatives.push(option(each, inputs))
    }
  }
  return { ...plan, span: span(inputs.periods), best: option(best, inputs), now: option(now, inputs), alternatives }
}
