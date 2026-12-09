import { Schema } from "effect"
import { IsoDate } from "./Time"
import { MarginRange } from "./Matchup"

export const ContestFormat = Schema.Literals(["categories", "points"])

export type ContestFormat = typeof ContestFormat.Type

export const Standing = Schema.Literals(["safe", "close", "lost"])

export type Standing = typeof Standing.Type

/** One margin a categories week is won on: a category, both sides' figures now and by the period's end. */
export const ContestLine = Schema.Struct({
  name: Schema.String.annotate({ description: "As the league abbreviates it: 'PTS', 'FG%'." }),
  mine: Schema.String.annotate({
    description: "Your figure so far, as the league prints it; empty before any is recorded.",
  }),
  theirs: Schema.String.annotate({ description: "Theirs, the same way." }),
  projected_mine: Schema.String.annotate({
    description: "Your median figure by the period's end, printed like `mine`; empty where unforecast.",
  }),
  projected_theirs: Schema.String.annotate({ description: "Theirs, the same way." }),
  win: Schema.Number.annotate({ description: "Your chance of winning it by the period's end." }),
  standing: Standing,
  locked: Schema.Boolean.annotate({ description: "Settled whatever the games left do: no move can turn it." }),
}).annotate({
  identifier: "ContestLine",
  description: "One margin a categories week is won on: a category, both sides' figures now and by the period's end.",
})

export type ContestLine = typeof ContestLine.Type

/** One move on the to-do list, and the margins it turns your way. */
export const ContestMove = Schema.Struct({
  key: Schema.String.annotate({ description: "The to-do item's key." }),
  title: Schema.String,
  flips: Schema.Array(Schema.String).annotate({
    description:
      "The close categories it pushes your way, by the league's name; empty in a points week, where the one margin it moves is `win_change`.",
  }),
  costs: Schema.Array(Schema.String).annotate({
    description: "The categories it pushes the other way (`Action.costs`), by the league's name.",
  }),
  win_change: Schema.NullOr(Schema.Number).annotate({ description: "What it does to the chance of winning the week." }),
  day: Schema.NullOr(IsoDate).annotate({ description: "The day it is made for (`Action.day`); None for any." }),
}).annotate({
  identifier: "ContestMove",
  description: "One move on the to-do list, and the margins it turns your way.",
})

export type ContestMove = typeof ContestMove.Type

/** The week as margins: one per category, or one of points, with the chance of winning and the moves that turn it. */
export const Contest = Schema.Struct({
  format: ContestFormat,
  win: Schema.Number.annotate({ description: "Your chance of winning the week, a tie counting half." }),
  margin: MarginRange.annotate({
    description: "How the week's margin falls: categories won less lost, or points for less points against.",
  }),
  lines: Schema.Array(ContestLine).annotate({
    description: "One per category, in the league's order; empty in a points week.",
  }),
  moves: Schema.Array(ContestMove).annotate({
    description: "The moves on the to-do list that turn a margin, most first; empty where none does.",
  }),
  games_mine: Schema.NullOr(Schema.Int).annotate({
    description:
      "Games your lineup has still to play this period: the starts its slots can seat where lineups are set day by day (`Side.starts_left`), else its rows' `Spot.games_left`; None where unknown.",
  }),
  games_theirs: Schema.NullOr(Schema.Int).annotate({ description: "Theirs, the same way." }),
}).annotate({
  identifier: "Contest",
  description:
    "The week as margins: one per category, or one of points, with the chance of winning and the moves that turn it.",
})

export type Contest = typeof Contest.Type
