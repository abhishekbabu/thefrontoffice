import { Schema } from "effect"
import { Instant } from "./Time"
import { Calibration } from "./Calibration"
import { LogMeasure } from "./TradeLog"

export const CallKind = Schema.Literals(["streamer", "trade", "market"])

export type CallKind = typeof CallKind.Type

/** One kind of call, counted: how many were made, how many can be read yet, how many went right. */
export const CallGrade = Schema.Struct({
  kind: CallKind,
  made: Schema.Int,
  graded: Schema.Int,
  hits: Schema.Int,
}).annotate({
  identifier: "CallGrade",
  description: "One kind of call, counted: how many were made, how many can be read yet, how many went right.",
})

export type CallGrade = typeof CallGrade.Type

/** One call the manager acted on, and whether it went the way it was made for. */
export const GradedCall = Schema.Struct({
  kind: CallKind,
  title: Schema.String.annotate({
    description: "As it was listed: 'Add Ware, drop Clarke'; a trade's sides: 'Kyrie → Ware'.",
  }),
  week: Schema.NullOr(Schema.Int).annotate({ description: "The round it was made in, where the league numbers them." }),
  at: Instant.annotate({ description: "When it was made, aware UTC." }),
  hit: Schema.NullOr(Schema.Boolean).annotate({
    description:
      "A streamer: whether a category it was added for was won — the week, where a week is won on points. A trade: whether you are ahead since. None until that can be read.",
  }),
  categories: Schema.Array(Schema.String).annotate({
    description: "A streamer's categories it was added for that were won.",
  }),
  since: Schema.NullOr(Schema.Number).annotate({
    description: "A trade's net since: what you got less what you gave, in `measure`.",
  }),
  measure: Schema.NullOr(LogMeasure).annotate({ description: "What a trade's net counts: points, or value." }),
}).annotate({
  identifier: "GradedCall",
  description: "One call the manager acted on, and whether it went the way it was made for.",
})

export type GradedCall = typeof GradedCall.Type

/** One week's chance as first forecast, kept so the week's result can be read against it — or, `replayed`, the week rebuilt as it stood before it began and simulated after the fact. */
export const KeptForecast = Schema.Struct({
  week: Schema.Int,
  win: Schema.Number.annotate({ description: "The chance of winning the week, a tie counting half." }),
  categories: Schema.Record(Schema.String, Schema.Number).annotate({
    description: "Each category's chance, in a week won on categories; empty otherwise.",
  }),
  at: Instant.annotate({ description: "When it was forecast, aware UTC." }),
  result: Schema.NullOr(Schema.Number).annotate({ description: "1 won, 0 lost, a half drawn; None until settled." }),
  category_results: Schema.Record(Schema.String, Schema.Number).annotate({
    description: "Each category's result the same way, once settled; empty otherwise.",
  }),
  begun: Schema.NullOr(Schema.Boolean).annotate({
    description:
      "Whether any of the week had been played when it was forecast: a chance priced on part of the week already in. None where that was not noted.",
  }),
  replayed: Schema.Boolean.annotate({
    description:
      "A hindcast, not the call as made: the week rebuilt as it stood before it began, from what was known then, and simulated after the fact.",
  }),
}).annotate({
  identifier: "KeptForecast",
  description:
    "One week's chance as first forecast, kept so the week's result can be read against it — or, `replayed`,\nthe week rebuilt as it stood before it began and simulated after the fact.",
})

export type KeptForecast = typeof KeptForecast.Type

/** How far a projection source missed over a set of games: one position's, or one player's. */
export const ProjectionMiss = Schema.Struct({
  label: Schema.String.annotate({ description: "The position, or the player's name." }),
  player_id: Schema.String.annotate({ description: "The player's id, for a player's row; empty for a position's." }),
  games: Schema.Int,
  miss: Schema.Number.annotate({
    description: "The mean of how far each game fell from its projection, in the league's scoring.",
  }),
  lean: Schema.Number.annotate({
    description: "Scored over projected, less one: +0.12 where games ran 12% over the projection.",
  }),
}).annotate({
  identifier: "ProjectionMiss",
  description: "How far a projection source missed over a set of games: one position's, or one player's.",
})

export type ProjectionMiss = typeof ProjectionMiss.Type

/** How a league's projection source has fared on your players since its projections were kept. */
export const ProjectionErrors = Schema.Struct({
  source: Schema.String.annotate({ description: "Whose projections they are: 'Sleeper'." }),
  games: Schema.Int,
  positions: Schema.Array(ProjectionMiss).annotate({ description: "By position, furthest miss first." }),
  players: Schema.Array(ProjectionMiss).annotate({ description: "By player, furthest lean either way first." }),
}).annotate({
  identifier: "ProjectionErrors",
  description: "How a league's projection source has fared on your players since its projections were kept.",
})

export type ProjectionErrors = typeof ProjectionErrors.Type

/** How good the app's calls have been in one league, from what it kept. */
export const Accuracy = Schema.Struct({
  since: Schema.NullOr(Instant).annotate({ description: "When the earliest record was kept; None before any." }),
  weeks: Schema.NullOr(Calibration).annotate({
    description: "Each week's chance against its result; None where the league's weeks are not forecast.",
  }),
  categories: Schema.NullOr(Calibration).annotate({
    description: "Each category's chance against its result; None outside a week won on categories.",
  }),
  grades: Schema.Array(CallGrade).annotate({ description: "One line per kind of call made." }),
  calls: Schema.Array(GradedCall).annotate({ description: "Every call graded, newest first." }),
  projections: Schema.NullOr(ProjectionErrors).annotate({
    description: "How the projections fared on your players; None where the league keeps none.",
  }),
  pooled: Schema.NullOr(Calibration).annotate({
    description:
      "Every settled week of every league forecast, pooled: shown where this league's own buckets are too thin (`THIN`). None otherwise.",
  }),
  pooled_leagues: Schema.Int.annotate({ description: "The leagues `pooled` is drawn from." }),
  replayed: Schema.NullOr(Calibration).annotate({
    description:
      "Every finished week's matchups replayed after the fact, not the calls as made: what the live chances cannot yet show early on. None where the league's weeks cannot be rebuilt.",
  }),
  history: Schema.Array(KeptForecast).annotate({
    description:
      "Each week `weeks` and `categories` read, newest first: the call as kept, or the week `replayed` where no call was kept before it began.",
  }),
}).annotate({
  identifier: "Accuracy",
  description: "How good the app's calls have been in one league, from what it kept.",
})

export type Accuracy = typeof Accuracy.Type
