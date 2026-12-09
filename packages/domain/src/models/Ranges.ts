import { Schema } from "effect"

export const Stance = Schema.Literals(["chase", "protect"])

export type Stance = typeof Stance.Type

/** One player's week as the simulation plays it: the 10th, 50th and 90th percentile of what he scores. */
export const ScoreRange = Schema.Struct({
  floor: Schema.Number.annotate({ description: "Tenth percentile: nine weeks in ten he scores at least this." }),
  median: Schema.Number,
  ceiling: Schema.Number.annotate({ description: "Ninetieth percentile: one week in ten he scores more." }),
  games: Schema.Int.annotate({
    description: "How many games the range sums: a week of three reads as three games' total, never a game's.",
  }),
  unit: Schema.String.annotate({
    description:
      "What it is counted in where that is not the league's points: 'value' for a category league's value (the scale of a game's Value), or the category a range of one category is in: '3PTM'.",
  }),
}).annotate({
  identifier: "ScoreRange",
  description: "One player's week as the simulation plays it: the 10th, 50th and 90th percentile of what he scores.",
})

export type ScoreRange = typeof ScoreRange.Type

/** A start/sit read by both players' ranges: who starts, who sits, and whether the odds turned it. */
export const RangeCall = Schema.Struct({
  start: ScoreRange,
  sit: ScoreRange,
  stance: Schema.NullOr(Stance).annotate({
    description:
      "Set where the start has the lower median and is still the better start for the week's odds: `chase` (behind, the higher ceiling) or `protect` (ahead, the higher floor). None otherwise.",
  }),
  category: Schema.String.annotate({
    description:
      "In a week won on categories, the close category you trail in that the start chases with the higher ceiling in it (`contest.chased`); `start` and `sit` are then each one's range in it. Empty otherwise.",
  }),
}).annotate({
  identifier: "RangeCall",
  description: "A start/sit read by both players' ranges: who starts, who sits, and whether the odds turned it.",
})

export type RangeCall = typeof RangeCall.Type
