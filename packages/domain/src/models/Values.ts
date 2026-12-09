import { Schema } from "effect"

export const Better = Schema.Literals(["higher", "lower"])

export type Better = typeof Better.Type

export const Tone = Schema.Literals(["neutral", "good", "warning"])

export type Tone = typeof Tone.Type

/** One headline figure: where the team stands before any reading happens. */
export const Stat = Schema.Struct({
  label: Schema.String.annotate({
    description: "Short name in the league's own vocabulary: 'Bank', 'Free transfers'.",
  }),
  value: Schema.String.annotate({
    description: "Already formatted for display, with its unit: '£2.5m', '340,112', '0-0'.",
  }),
  tone: Tone.annotate({
    description:
      "Whether this figure should pull the eye. 'warning' for something costing points now — points left on the bench, an expiring allowance — and 'good' for headroom worth spending.",
  }),
  url: Schema.String.annotate({
    description: "Where the figure comes from, to open: the article a headline is from. Empty for most.",
  }),
  better: Schema.NullOr(Better).annotate({
    description: "Which way this figure improves; null where it does not compare, like an opponent or a college.",
  }),
  hint: Schema.String.annotate({
    description: "What the label means, where it is the app's own measure rather than the league's: a tooltip.",
  }),
}).annotate({
  identifier: "Stat",
  description:
    "One headline figure: where the team stands before any reading happens.\n\nComputed by the provider from league state, never by the model — these are\nexact and a hallucinated rank or bank balance would be worse than none.",
})

export type Stat = typeof Stat.Type
