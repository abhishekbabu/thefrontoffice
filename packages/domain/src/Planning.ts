import type { MoveBudget } from "./models/Moves"

/**
 * What a competition hands the move planner (`domain/models/planner.py`'s
 * `PlanInputs`): the periods, the moves on offer, the allowance and the
 * boosts. Never on the wire, so plain records; the plan it makes is the
 * contract's `MovePlan`.
 */

/** One period of the plan: its number, its label, and what the roster as it stands expects in it. */
export interface PlanPeriod {
  readonly period: number
  readonly label: string
  readonly base: number
}

/** A move on offer, with what it adds in each period it is held. */
export interface CandidateMove {
  readonly move_id: string
  readonly title: string
  readonly add_id: string
  readonly add_name: string
  readonly drop_id: string
  readonly drop_name: string
  /** What it adds in each period, `PlanInputs.periods` order. */
  readonly gains: ReadonlyArray<number>
  /** What it costs from the funds; negative where it frees money. */
  readonly cost: number
  /** The capped group the incoming player joins: his club. */
  readonly joins: string
  readonly leaves: string
}

/** A one-off power to play on one period: a chip. */
export interface Boost {
  readonly name: string
  /** Which issue of it; empty reads as `name`. */
  readonly key: string
  readonly periods: ReadonlyArray<number>
  readonly gains: ReadonlyArray<number>
  readonly frees_moves: boolean
  readonly rebuilds: boolean
  /** Periods it can still be played on after the plan's last. */
  readonly later: number
}

export const boost = (fields: Pick<Boost, "name" | "periods"> & Partial<Boost>): Boost => ({
  key: "",
  gains: [],
  frees_moves: false,
  rebuilds: false,
  later: 0,
  ...fields,
})

/** `key`, or `name` where the league issues it once. */
export const boostId = (b: Boost): string => b.key || b.name

/** How the free moves come back each period. */
export interface MoveRenewal {
  readonly per_period: number
  readonly cap: number | null
  readonly rolls: boolean
}

/** What a period expects with several moves made at once and a boost played, the lineup re-picked with all of them. */
export interface Lineups {
  readonly expected: (k: number, moves: ReadonlySet<string>, boost: string) => number
}

export interface PlanInputs {
  readonly periods: ReadonlyArray<PlanPeriod>
  readonly candidates: ReadonlyArray<CandidateMove>
  readonly allowance: MoveBudget
  readonly renewal: MoveRenewal
  readonly boosts: ReadonlyArray<Boost>
  readonly funds: number | null
  readonly funds_label: string
  readonly room: Readonly<Record<string, number>>
  readonly budget: ReadonlyArray<MoveBudget>
  readonly unit: string
  readonly lineups: Lineups | null
}

export const planInputs = (fields: Pick<PlanInputs, "allowance" | "renewal"> & Partial<PlanInputs>): PlanInputs => ({
  periods: [],
  candidates: [],
  boosts: [],
  funds: null,
  funds_label: "",
  room: {},
  budget: [],
  unit: "pts",
  lineups: null,
  ...fields,
})
