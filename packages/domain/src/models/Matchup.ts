import { Schema } from "effect"

/** How the margin falls across the simulated weeks: positive is a win. */
export const MarginRange = Schema.Struct({
  low: Schema.Number.annotate({ description: "Tenth percentile: four weeks in five end above it." }),
  median: Schema.Number,
  high: Schema.Number.annotate({ description: "Ninetieth percentile: four weeks in five end below it." }),
}).annotate({
  identifier: "MarginRange",
  description: "How the margin falls across the simulated weeks: positive is a win.",
})

export type MarginRange = typeof MarginRange.Type
