import { Schema } from "effect"

export const Drift = Schema.Literals(["right", "low", "high"])

export type Drift = typeof Drift.Type

/** Matchups the simulation gave a similar chance, and how often that side won. */
export const CalibrationBucket = Schema.Struct({
  low: Schema.Number,
  high: Schema.Number,
  matchups: Schema.Int,
  predicted: Schema.Number,
  won: Schema.Number,
  drift: Drift.annotate({
    description: "Whether this bucket's chances were about right, said too low or said too high.",
  }),
}).annotate({
  identifier: "CalibrationBucket",
  description: "Matchups the simulation gave a similar chance, and how often that side won.",
})

export type CalibrationBucket = typeof CalibrationBucket.Type

/** How the simulation's chances compared with what happened. */
export const Calibration = Schema.Struct({
  matchups: Schema.Int,
  brier: Schema.Number.annotate({
    description: "Mean squared error of the chances; 0 is perfect, 0.25 is a coin flip.",
  }),
  buckets: Schema.Array(CalibrationBucket),
  drift: Schema.NullOr(Drift).annotate({
    description: "Whether the chances were about right overall, said too low or said too high; None before any.",
  }),
}).annotate({ identifier: "Calibration", description: "How the simulation's chances compared with what happened." })

export type Calibration = typeof Calibration.Type
