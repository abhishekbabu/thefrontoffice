import { Schema } from "effect"
import { RoleDependence } from "./Roles"

export const Holder = Schema.Literals(["mine", "rival", "free"])

export type Holder = typeof Holder.Type

export const StartSource = Schema.Literals(["reported", "inferred"])

export type StartSource = typeof StartSource.Type

export const TrendWay = Schema.Literals(["up", "down", "flat"])

export type TrendWay = typeof TrendWay.Type

/** One share of the game, over his last few games beside his season. */
export const Opportunity = Schema.Struct({
  label: Schema.String.annotate({ description: "What it counts, short: 'Min', 'Snap %', 'xGI/90'." }),
  recent: Schema.Number,
  season: Schema.Number,
  way: TrendWay,
  percent: Schema.Boolean.annotate({ description: "Whether the figures are shares of one, shown as percentages." }),
  run: Schema.Array(Schema.Number).annotate({
    description: "Each recent game's figure, oldest first: the row's sparkline.",
  }),
}).annotate({
  identifier: "Opportunity",
  description: "One share of the game, over his last few games beside his season.",
})

export type Opportunity = typeof Opportunity.Type

/** One player's shares of the game, which way each moved, and why where it is known. */
export const UsageTrend = Schema.Struct({
  player_id: Schema.String.annotate({ description: "His id on the league's platform: what Add and Watch act on." }),
  name: Schema.String,
  position: Schema.String,
  team: Schema.String,
  status: Schema.String.annotate({ description: "His injury status in the platform's words; empty when fit." }),
  held: Holder,
  games: Schema.Int.annotate({ description: "The recent games the figures rest on." }),
  measures: Schema.Array(Opportunity).annotate({ description: "His shares, the one that matters most first." }),
  rising: Schema.Boolean.annotate({ description: "Whether his role is growing, if not yet breaking out (`rising`)." }),
  breakout: Schema.Boolean.annotate({ description: "Whether his role is breaking out (`breakout`)." }),
  lift: Schema.Number.annotate({ description: "How far his shares moved together (`lift`): the board's order." }),
  reason: Schema.NullOr(RoleDependence).annotate({
    description: "The teammate whose absence his role grew in, where one is out; null otherwise.",
  }),
  new_starter: Schema.Boolean.annotate({
    description: "Whether he started each of his recent games after coming off the bench before.",
  }),
  start_source: Schema.NullOr(StartSource).annotate({
    description:
      "Where his starts were read from (`new_starter`): reported by a box score or the game, or inferred from his playing time where none named its starters; null where no starts were read.",
  }),
}).annotate({
  identifier: "UsageTrend",
  description: "One player's shares of the game, which way each moved, and why where it is known.",
})

export type UsageTrend = typeof UsageTrend.Type

/** A league's board of usage trends: yours, the rising roles on the wire, and the league's. */
export const UsageTrends = Schema.Struct({
  recent: Schema.String.annotate({ description: "What the recent figures cover: 'last 5 games', 'last 3 weeks'." }),
  season: Schema.String.annotate({ description: "What they are set beside: 'season', 'last 6 wks'." }),
  trends: Schema.Array(UsageTrend).annotate({ description: "Biggest lift first." }),
  wire_rising: Schema.Int.annotate({
    description: "Every rising role nobody holds, the board's cap aside: what the page opens on.",
  }),
  wire_breakouts: Schema.Int.annotate({ description: "How many of `wire_rising` are breaking out." }),
  watchable: Schema.Boolean.annotate({
    description: "Whether a free agent can be starred, so the to-do list names an add once his role opens.",
  }),
}).annotate({
  identifier: "UsageTrends",
  description: "A league's board of usage trends: yours, the rising roles on the wire, and the league's.",
})

export type UsageTrends = typeof UsageTrends.Type
