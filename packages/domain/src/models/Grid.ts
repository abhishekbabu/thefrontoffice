import { Schema } from "effect"
import { Stat, Tone } from "./Values"

/** A per-club figure the grid carries, as a column. */
export const GridFigure = Schema.Struct({
  label: Schema.String.annotate({ description: "The column heading: 'B2B', 'Σ'." }),
  hint: Schema.String.annotate({ description: "What it counts, said on hover." }),
  lower_is_better: Schema.Boolean.annotate({ description: "Whether fewer is what a manager wants." }),
}).annotate({ identifier: "GridFigure", description: "A per-club figure the grid carries, as a column." })

export type GridFigure = typeof GridFigure.Type

/** How hard one opponent is to face, against one position or against every one at once. */
export const GridStrength = Schema.Struct({
  position: Schema.String.annotate({ description: "The position it is read against; empty for every one at once." }),
  rank: Schema.Int.annotate({
    description: "Lower is easier: 1 the softest defense, or the platform's own lowest difficulty.",
  }),
  scale: Schema.Int.annotate({
    description: "The rank's hardest: the number of defenses ranked, or the platform's top rating.",
  }),
  detail: Schema.String.annotate({ description: "The rank in words, for a reader: '4th-most to RBs (24.1 a game)'." }),
  tone: Tone.annotate({ description: "Good in the easiest quarter of the scale, warning in the hardest." }),
}).annotate({
  identifier: "GridStrength",
  description: "How hard one opponent is to face, against one position or against every one at once.",
})

export type GridStrength = typeof GridStrength.Type

/** One game a club plays in one period. */
export const GridGame = Schema.Struct({
  opponent: Schema.String.annotate({ description: "The club it faces, as the grid's rows abbreviate clubs." }),
  home: Schema.Boolean,
  strength: Schema.Array(GridStrength).annotate({
    description: "How hard the opponent is: against every position (empty `position`), and against each where read.",
  }),
}).annotate({ identifier: "GridGame", description: "One game a club plays in one period." })

export type GridGame = typeof GridGame.Type

/** One period a lineup is set for: a day, a week, a gameweek. */
export const GridPeriod = Schema.Struct({
  key: Schema.String.annotate({ description: "Identifies it: an ISO day, a week's number." }),
  label: Schema.String.annotate({ description: "Its column heading, short: 'Mon 30', 'W15', 'GW16'." }),
  title: Schema.String.annotate({ description: "Its full name, where the heading shortens it: 'Mon 30 Nov'." }),
  mark: Schema.String.annotate({
    description: "What the league marks it as, in a word: 'playoffs'. Empty for an ordinary period.",
  }),
  off: Schema.Boolean.annotate({
    description: "Fewer clubs play in it than in the grid's median period: a gap to stream into.",
  }),
  yours: Schema.NullOr(Schema.Int).annotate({
    description: "The games your lineup can start in it, where lineups are set by the period.",
  }),
  theirs: Schema.NullOr(Schema.Int).annotate({ description: "Your opponent's, counted the same way." }),
  open: Schema.NullOr(Schema.Int).annotate({
    description: "Slots your lineup leaves empty in it, where a pickup's game would start; None where not counted.",
  }),
  fits: Schema.Array(Schema.String).annotate({
    description: "The positions a pickup could start at in it: each a slot left open can take. Empty where none.",
  }),
  facing: Schema.String.annotate({
    description: "Your fantasy opponent in it, where the league's schedule says; empty where not.",
  }),
  against: Schema.Record(Schema.String, Schema.Int).annotate({
    description: "That opponent's rostered players on each club, by club; empty where `facing` is.",
  }),
}).annotate({ identifier: "GridPeriod", description: "One period a lineup is set for: a day, a week, a gameweek." })

export type GridPeriod = typeof GridPeriod.Type

/** One club across the grid's periods. */
export const GridRow = Schema.Struct({
  club: Schema.String,
  yours: Schema.Int.annotate({ description: "Your rostered players on it." }),
  theirs: Schema.Int.annotate({ description: "Your opponent's rostered players on it." }),
  games: Schema.Array(Schema.Array(GridGame)).annotate({
    description: "Its games in each of the grid's periods, in order: none a bye or blank, two a double.",
  }),
  figures: Schema.Record(Schema.String, Schema.Int).annotate({
    description: "Its value for each of the grid's `figures`, by the figure's label.",
  }),
  run: Schema.NullOr(Stat).annotate({
    description: "Its run through the marked periods in a word ('easy', 'hard', 'mixed'), toned; None unmarked.",
  }),
}).annotate({ identifier: "GridRow", description: "One club across the grid's periods." })

export type GridRow = typeof GridRow.Type

/** A lineup slot that takes several positions but not every one, as the league's slots read: G for PG and SG. */
export const PositionGroup = Schema.Struct({
  label: Schema.String.annotate({ description: "The slot, as the league names it." }),
  positions: Schema.Array(Schema.String).annotate({
    description: "The positions it takes, in the order a filter offers them.",
  }),
}).annotate({
  identifier: "PositionGroup",
  description:
    "A lineup slot that takes several positions but not every one, as the league's slots read: G for PG and SG.",
})

export type PositionGroup = typeof PositionGroup.Type

/** Every club's games over the league's lineup periods, and how hard each is. */
export const ScheduleGrid = Schema.Struct({
  period: Schema.String.annotate({
    description: "What a column is, in the league's words: 'day', 'week', 'gameweek'.",
  }),
  periods: Schema.Array(GridPeriod),
  rows: Schema.Array(GridRow).annotate({ description: "Alphabetical by club." }),
  figures: Schema.Array(GridFigure).annotate({ description: "The per-club figures every row carries." }),
  positions: Schema.Array(Schema.String).annotate({
    description:
      "The positions a game's strength is read against, in the order a filter offers them; empty where only every position at once is.",
  }),
  groups: Schema.Array(PositionGroup).annotate({
    description: "The league's slots that take several of `positions` but not all: a filter by one means its own.",
  }),
  numbered: Schema.Boolean.annotate({
    description: "Whether a cell says its rank as a number, beside its tone and mark.",
  }),
  idle: Schema.String.annotate({
    description: "What a club's period without a game is called: 'bye', 'blank'. Empty to say nothing.",
  }),
  note: Schema.String.annotate({ description: "Why the grid is not to be read as complete; empty for most." }),
}).annotate({
  identifier: "ScheduleGrid",
  description: "Every club's games over the league's lineup periods, and how hard each is.",
})

export type ScheduleGrid = typeof ScheduleGrid.Type
