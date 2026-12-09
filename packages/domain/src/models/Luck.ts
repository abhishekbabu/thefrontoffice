import { Schema } from "effect"
import { IsoDate } from "./Time"

export const Fortune = Schema.Literals(["lucky", "unlucky", "even"])

export type Fortune = typeof Fortune.Type

export const InjuryUnit = Schema.Literals(["pts", "cats"])

export type InjuryUnit = typeof InjuryUnit.Type

export const LineupUnit = Schema.Literals(["starts", "pts"])

export type LineupUnit = typeof LineupUnit.Type

/** One player you rostered, out hurt over the weeks counted. */
export const Absence = Schema.Struct({
  player_id: Schema.String,
  player: Schema.String,
  missed: Schema.Int.annotate({ description: "The games his club played while he was out hurt." }),
  started: Schema.Int.annotate({
    description:
      "Of those, the games a healthy lineup would have started him over whoever did, or in a slot left empty.",
  }),
  lost: Schema.NullOr(Schema.Number).annotate({
    description: "What those starts would have added, in fantasy points; None where weeks are won on categories.",
  }),
}).annotate({ identifier: "Absence", description: "One player you rostered, out hurt over the weeks counted." })

export type Absence = typeof Absence.Type

/** Starts or points your lineups left on the bench in one week, by one player. */
export const BenchedStart = Schema.Struct({
  week: Schema.Int,
  player_id: Schema.String,
  player: Schema.String,
  lost: Schema.Number.annotate({
    description: "What starting him would have added, counted in the season's `LineupEfficiency.unit`.",
  }),
  times: Schema.Int.annotate({
    description: "How many of the week's lineups left him out when he would have added: nights, or one.",
  }),
  day: Schema.NullOr(IsoDate).annotate({
    description: "The day it happened, where the lineup is set by day and it was one day.",
  }),
  armband: Schema.Boolean.annotate({
    description: "The captaincy, not a place in the lineup: `player` is who should have worn it.",
  }),
  inferred: Schema.Boolean.annotate({
    description:
      "Who could start that week was inferred, not read: the platform kept no slots for it, and reading one the other way changes the best lineup.",
  }),
}).annotate({
  identifier: "BenchedStart",
  description: "Starts or points your lineups left on the bench in one week, by one player.",
})

export type BenchedStart = typeof BenchedStart.Type

/** One week a different roster changed — the best lineups, or a healthy one: the categories it would have won, or the result. */
export const LineupCost = Schema.Struct({
  week: Schema.Int,
  was: Schema.Literals(["win", "loss", "tie"]),
  could: Schema.Literals(["win", "loss", "tie"]).annotate({ description: "The week's result with the other roster." }),
  categories: Schema.Array(Schema.String).annotate({
    description: "The categories the other roster would have won that yours did not.",
  }),
  inferred: Schema.Boolean.annotate({
    description: "Whether any of the week's best lineups is inferred (`BenchedStart.inferred`).",
  }),
}).annotate({
  identifier: "LineupCost",
  description:
    "One week a different roster changed — the best lineups, or a healthy one: the categories it would have won,\nor the result.",
})

export type LineupCost = typeof LineupCost.Type

/** What players out hurt cost your weeks: each at his usual game, in the place of whoever started instead. */
export const InjuryCost = Schema.Struct({
  unit: InjuryUnit,
  weeks: Schema.Int.annotate({ description: "How many weeks it counts: those you played somebody in." }),
  lost: Schema.Number.annotate({
    description: "What a healthy roster would have added a week, on average: points, or categories won net.",
  }),
  flipped: Schema.Array(LineupCost).annotate({
    description: "The weeks a healthy roster would have turned: the result, better.",
  }),
  absences: Schema.Array(Absence).annotate({
    description: "Who was out, the most games a healthy lineup would have started first.",
  }),
}).annotate({
  identifier: "InjuryCost",
  description:
    "What players out hurt cost your weeks: each at his usual game, in the place of whoever started instead.",
})

export type InjuryCost = typeof InjuryCost.Type

/** What your lineups got against the best they could have been. */
export const LineupEfficiency = Schema.Struct({
  unit: LineupUnit,
  scored: Schema.Number,
  best: Schema.Number,
  share: Schema.NullOr(Schema.Number).annotate({
    description: "`scored` over `best`, 0 to 1; None where the best scored nothing.",
  }),
  categories: Schema.NullOr(Schema.Int).annotate({
    description:
      "Categories the best lineups would have won over the season that yours did not, net of any they would have lost; None where weeks are won on points or cannot be re-scored.",
  }),
}).annotate({
  identifier: "LineupEfficiency",
  description: "What your lineups got against the best they could have been.",
})

export type LineupEfficiency = typeof LineupEfficiency.Type

/** Wins, losses and ties. */
export const WinLoss = Schema.Struct({
  wins: Schema.Int,
  losses: Schema.Int,
  ties: Schema.Int,
}).annotate({ identifier: "WinLoss", description: "Wins, losses and ties." })

export type WinLoss = typeof WinLoss.Type

/** One team's season against its schedule and against everyone. */
export const TeamLuck = Schema.Struct({
  team_id: Schema.String,
  name: Schema.String,
  mine: Schema.Boolean,
  record: Schema.NullOr(WinLoss).annotate({
    description: "Its head-to-head record over the weeks counted; None where it plays no head-to-heads.",
  }),
  all_play: WinLoss.annotate({ description: "Its record had it played every other team every week counted." }),
  expected_wins: Schema.NullOr(Schema.Number).annotate({
    description: "The wins its all-play rate earns over the weeks it played somebody, a tie half one.",
  }),
  luck: Schema.NullOr(Schema.Number).annotate({
    description: "Wins over `expected_wins`, a tie half one: above nought the schedule helped.",
  }),
}).annotate({ identifier: "TeamLuck", description: "One team's season against its schedule and against everyone." })

export type TeamLuck = typeof TeamLuck.Type

/** Luck and lineup efficiency over the regular season played so far. */
export const SeasonLuck = Schema.Struct({
  weeks: Schema.Int.annotate({ description: "How many weeks it counts." }),
  through: Schema.NullOr(Schema.Int).annotate({ description: "The last week counted; None before any is settled." }),
  fortune: Schema.NullOr(Fortune).annotate({
    description: "What your luck adds up to; None where there is no head-to-head record to judge.",
  }),
  teams: Schema.Array(TeamLuck).annotate({ description: "Every team, luckiest first; yours is `mine`." }),
  lineup: Schema.NullOr(LineupEfficiency).annotate({
    description: "Your lineups against the best ones; None where they cannot be read.",
  }),
  benched: Schema.Array(BenchedStart).annotate({
    description: "What your lineups left on the bench, by week and player, the most first.",
  }),
  costs: Schema.Array(LineupCost).annotate({
    description: "The weeks the best lineups would have turned a category or the result.",
  }),
  injuries: Schema.NullOr(InjuryCost).annotate({
    description: "What players out hurt cost your weeks; None where who was out cannot be read.",
  }),
}).annotate({
  identifier: "SeasonLuck",
  description: "Luck and lineup efficiency over the regular season played so far.",
})

export type SeasonLuck = typeof SeasonLuck.Type
