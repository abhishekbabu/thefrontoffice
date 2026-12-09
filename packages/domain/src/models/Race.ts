import { Schema } from "effect"

export const RaceStatus = Schema.Literals(["clinched", "eliminated", "live", "open"])

export type RaceStatus = typeof RaceStatus.Type

export const RaceTarget = Schema.Literals(["playoffs", "bye", "first"])

export type RaceTarget = typeof RaceTarget.Type

export const RaceWay = Schema.Literals(["clinches", "eliminated"])

export type RaceWay = typeof RaceWay.Type

/** One head-to-head this week going one way, said from one side: 'Hoops losing'. */
export const RaceResult = Schema.Struct({
  team_id: Schema.String,
  team: Schema.String,
  wins: Schema.Boolean.annotate({ description: "Whether the side named wins it; false where it loses." }),
  mine: Schema.Boolean.annotate({ description: "Whether the side named is the team the scenario is for." }),
}).annotate({
  identifier: "RaceResult",
  description: "One head-to-head this week going one way, said from one side: 'Hoops losing'.",
})

export type RaceResult = typeof RaceResult.Type

/** This week's results that settle it, all of them together; none where nothing this week can stop it. */
export const RaceCondition = Schema.Struct({
  results: Schema.Array(RaceResult),
  tiebreak: Schema.Boolean.annotate({
    description: "Whether it then holds only on the tiebreak: level on record with a rival, settled by `tiebreak`.",
  }),
  chance: Schema.NullOr(Schema.Number).annotate({
    description: "How often the season's simulation has this week go this way; None where none ran.",
  }),
}).annotate({
  identifier: "RaceCondition",
  description: "This week's results that settle it, all of them together; none where nothing this week can stop it.",
})

export type RaceCondition = typeof RaceCondition.Type

/** One way one team's race can be settled this week: any of its conditions does it. */
export const RaceScenario = Schema.Struct({
  target: RaceTarget,
  way: RaceWay,
  conditions: Schema.Array(RaceCondition).annotate({
    description: "Any one settles it; a condition with no results already has.",
  }),
  said: Schema.String.annotate({ description: "It in words, every condition: 'Clinches a bye with a win, or ...'." }),
  chance: Schema.NullOr(Schema.Number).annotate({
    description: "How often the season's simulation settles it this week; None where none ran.",
  }),
}).annotate({
  identifier: "RaceScenario",
  description: "One way one team's race can be settled this week: any of its conditions does it.",
})

export type RaceScenario = typeof RaceScenario.Type

/** One team's race: where it stands for each place, and the line that says it. */
export const RaceTeam = Schema.Struct({
  team_id: Schema.String,
  name: Schema.String,
  record: Schema.String,
  mine: Schema.Boolean,
  line: Schema.String.annotate({
    description: "The race in a line: 'Clinches with a win, or a loss and Hoops losing'.",
  }),
  live: Schema.Boolean.annotate({
    description: "Whether this week's results can settle anything for it not settled already.",
  }),
  status: RaceStatus.annotate({
    description: "Where its playoff place stands: clinched, out, live this week, or open.",
  }),
  playoffs: Schema.NullOr(Schema.Number).annotate({
    description: "Its chance of a playoff place, from the season's simulation; None where none ran.",
  }),
  scenarios: Schema.Array(RaceScenario).annotate({
    description: "Every place it can clinch or lose this week, or already has: playoffs first.",
  }),
}).annotate({
  identifier: "RaceTeam",
  description: "One team's race: where it stands for each place, and the line that says it.",
})

export type RaceTeam = typeof RaceTeam.Type

/** Every team's playoff race this week, in table order. */
export const PlayoffRace = Schema.Struct({
  week: Schema.Int,
  spots: Schema.Int,
  byes: Schema.Int,
  tiebreak: Schema.String.annotate({ description: "What settles a level record, as the league names it: 'points'." }),
  final: Schema.Boolean.annotate({ description: "Whether this is the regular season's last week." }),
  with_win: Schema.NullOr(Schema.Number).annotate({
    description: "Your playoff chance if you win this week, from the simulation; None without one.",
  }),
  with_loss: Schema.NullOr(Schema.Number).annotate({ description: "The same if you lose." }),
  teams: Schema.Array(RaceTeam),
}).annotate({ identifier: "PlayoffRace", description: "Every team's playoff race this week, in table order." })

export type PlayoffRace = typeof PlayoffRace.Type
