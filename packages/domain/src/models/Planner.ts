import { Schema } from "effect"
import { MoveBudget } from "./Moves"

/** One move: who comes in and who goes. */
export const PlanMove = Schema.Struct({
  move_id: Schema.String,
  title: Schema.String.annotate({ description: "'Wirtz for Cherki': who comes in, for whom." }),
  add_id: Schema.String,
  add_name: Schema.String,
  drop_id: Schema.String,
  drop_name: Schema.String,
}).annotate({ identifier: "PlanMove", description: "One move: who comes in and who goes." })

export type PlanMove = typeof PlanMove.Type

/** One period of a plan: the moves made in it, the allowance spent, the boost played, and what it expects. */
export const PlanStep = Schema.Struct({
  period: Schema.Int,
  label: Schema.String,
  moves: Schema.Array(PlanMove),
  free: Schema.Int.annotate({ description: "Free moves going into it." }),
  hits: Schema.Number.annotate({ description: "What the moves past the free ones cost, in points." }),
  boost: Schema.String.annotate({ description: "The boost played on it: 'Bench Boost'; empty for none." }),
  expected: Schema.Number.annotate({
    description: "What the period expects with the plan as made so far, hits taken off.",
  }),
  rolled: Schema.Boolean.annotate({
    description:
      "Whether a free move was kept for later: none made, one there to make, no boost, and free moves that carry over (`MoveRenewal.rolls`).",
  }),
}).annotate({
  identifier: "PlanStep",
  description:
    "One period of a plan: the moves made in it, the allowance spent, the boost played, and what it expects.",
})

export type PlanStep = typeof PlanStep.Type

/** One schedule of moves over the periods, and what it gains over making none. */
export const PlanOption = Schema.Struct({
  steps: Schema.Array(PlanStep),
  gain: Schema.Number.annotate({ description: "Points over the periods beyond the roster as it stands, hits off." }),
}).annotate({
  identifier: "PlanOption",
  description: "One schedule of moves over the periods, and what it gains over making none.",
})

export type PlanOption = typeof PlanOption.Type

/** The moves worth making over the periods ahead: the best schedule, making them all now, and the runners-up. */
export const MovePlan = Schema.Struct({
  span: Schema.String.annotate({ description: "The periods covered: 'GW15–18'. Empty once none are left." }),
  best: PlanOption,
  now: Schema.NullOr(PlanOption).annotate({
    description: "Every move made in the first period and no boost: what 'transfer now' gains.",
  }),
  alternatives: Schema.Array(PlanOption).annotate({ description: "The next best schedules, best first." }),
  budget: Schema.Array(MoveBudget),
  allowance: Schema.NullOr(MoveBudget).annotate({
    description: "The moves the plan was rationed by (`PlanInputs.allowance`): transfers, or adds.",
  }),
  unit: Schema.String.annotate({
    description: "What `expected` and `gain` count, as the page says it: 'pts', 'value'.",
  }),
  funds: Schema.String.annotate({
    description: "Money in the bank, as the league says it; empty where moves cost none.",
  }),
}).annotate({
  identifier: "MovePlan",
  description:
    "The moves worth making over the periods ahead: the best schedule, making them all now, and the runners-up.",
})

export type MovePlan = typeof MovePlan.Type
