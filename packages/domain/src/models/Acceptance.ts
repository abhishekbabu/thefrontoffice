import { Schema } from "effect"

export const Likelihood = Schema.Literals(["likely", "maybe", "long_shot"])

export type Likelihood = typeof Likelihood.Type

/** Whether the other side would take a trade, and why: carried in a word, not a colour. */
export const Acceptance = Schema.Struct({
  likelihood: Likelihood,
  reasons: Schema.Array(Schema.String).annotate({
    description:
      "Why, the deciding reason first: 'they give a top-10 name for a top-60', 'their lineup loses 0.07 categories a week'.",
  }),
  gap: Schema.NullOr(Schema.Number).annotate({
    description:
      "What they give up in perceived price beyond what they get, 1 being the pool's first name; null where the platform publishes no signal to price names on.",
  }),
  tolerated: Schema.NullOr(Schema.Number).annotate({
    description: "The widest gap the league's managers take, from its completed trades where any.",
  }),
}).annotate({
  identifier: "Acceptance",
  description: "Whether the other side would take a trade, and why: carried in a word, not a colour.",
})

export type Acceptance = typeof Acceptance.Type
