import { Schema } from "effect"
import { Instant, IsoDate } from "./Time"
import { ActivityRow } from "./Activity"
import { PlayerRef } from "./Players"
import { FixtureRun } from "./Season"
import { Stat, Tone } from "./Values"

export const Outcome = Schema.Literals(["won", "lost", "drawn"])

export type Outcome = typeof Outcome.Type

/** A league the user is in, in whatever platform the competition uses. */
export const LeagueRef = Schema.Struct({
  league_id: Schema.String,
  name: Schema.String,
  detail: Schema.String,
  url: Schema.String,
  public: Schema.Boolean,
}).annotate({
  identifier: "LeagueRef",
  description: "A league the user is in, in whatever platform the competition uses.",
})

export type LeagueRef = typeof LeagueRef.Type

/** One real-world game behind a fantasy week. */
export const Match = Schema.Struct({
  label: Schema.String.annotate({ description: "When it kicks off, already formatted." }),
  home: Schema.String,
  away: Schema.String,
  detail: Schema.String.annotate({
    description: "Difficulty, status, or whatever that competition reads off a fixture.",
  }),
  tone: Tone,
  home_score: Schema.NullOr(Schema.Int).annotate({ description: "Points on the board once it has kicked off." }),
  away_score: Schema.NullOr(Schema.Int),
  kickoff: Schema.NullOr(Instant).annotate({
    description: "When it starts, in UTC, for the page to show in the viewer's own zone.",
  }),
  yours: Schema.Array(PlayerRef).annotate({
    description: "Your players in this game, starters first. Empty where you have none.",
  }),
  theirs: Schema.Array(PlayerRef).annotate({
    description: "Your opponent's players in this game, starters first; empty where none.",
  }),
}).annotate({
  identifier: "Match",
  description:
    "One real-world game behind a fantasy week.\n\nDistinct from a fantasy fixture: this is two actual clubs, on a date, and\nit is what a projection is a projection *about*.",
})

export type Match = typeof Match.Type

/** One week of your own season, played or still to come. */
export const ScheduleRow = Schema.Struct({
  label: Schema.String.annotate({ description: "What the league calls the week: 'Week 3', 'GW 12'." }),
  week: Schema.Int.annotate({ description: "Its number in the season, as a simulated season numbers it." }),
  date: Schema.String.annotate({ description: "When it is played, in the reader's words: 'Sep 14', 'Sat 13 Sep'." }),
  opponent: Schema.String.annotate({
    description: "Who you play. Empty on a bye, which is not an opponent named 'bye'.",
  }),
  detail: Schema.String.annotate({ description: "Their record, or however the league identifies them." }),
  result: Schema.String.annotate({
    description: "The score once it is played, the score so far while it is, and nothing before that.",
  }),
  outcome: Schema.NullOr(Outcome).annotate({
    description: "How it ended, once it has; None before, and while it is being played.",
  }),
  is_current: Schema.Boolean,
  marks: Schema.Array(Schema.String).annotate({
    description: "What else falls in the week, in the league's words: 'Trade deadline'. Empty for most.",
  }),
  playoffs: Schema.Boolean,
  win: Schema.NullOr(Schema.Number).annotate({
    description:
      "Your chance of winning it, for a week not yet decided in a simulated season: the week's own forecast for the week being played, the season's simulation for those after it. None otherwise.",
  }),
  categories: Schema.Record(Schema.String, Outcome).annotate({
    description:
      "How each category ended for you, by the league's name, in its order, once a week won on categories is settled; empty before then, and in a points league.",
  }),
}).annotate({ identifier: "ScheduleRow", description: "One week of your own season, played or still to come." })

export type ScheduleRow = typeof ScheduleRow.Type

/** One team in the league table. */
export const StandingRow = Schema.Struct({
  rank: Schema.Int,
  name: Schema.String,
  detail: Schema.String.annotate({ description: "Manager, or however the league identifies the entry." }),
  record: Schema.String.annotate({ description: "In the league's own terms: '3-1', '2W 1D 1L'." }),
  points: Schema.String.annotate({ description: "What the table is actually sorted on." }),
  team_id: Schema.String.annotate({
    description: "Addresses this team's roster. Empty where the platform cannot serve one.",
  }),
  playoffs: Schema.String.annotate({
    description: "Chance of a playoff place, formatted. Empty where the season is not simulated.",
  }),
  points_against: Schema.String.annotate({ description: "Points scored against, formatted; empty where none." }),
  waiver_budget: Schema.String.annotate({ description: "Waiver budget left, formatted: '$73'. Empty where none." }),
  waiver_order: Schema.String.annotate({ description: "Place in the waiver order: '3'. Empty where none." }),
  is_mine: Schema.Boolean,
}).annotate({ identifier: "StandingRow", description: "One team in the league table." })

export type StandingRow = typeof StandingRow.Type

/** The league beyond this week: where the season goes, and where you sit. */
export const LeagueSchedule = Schema.Struct({
  headline: Schema.Array(Stat).annotate({
    description: "Your season in figures: record, place, points, playoff chance.",
  }),
  season: Schema.Array(ScheduleRow),
  standings: Schema.Array(StandingRow),
  matches: Schema.Array(Match),
  activity: Schema.Array(ActivityRow),
}).annotate({
  identifier: "LeagueSchedule",
  description:
    "The league beyond this week: where the season goes, and where you sit.\n\nEvery section is optional because the platforms genuinely differ — a\nclassic FPL league has a table and no head-to-head season, and FPL has no\ntransaction feed at all. An empty section renders as nothing rather than as\nan empty promise.",
})

export type LeagueSchedule = typeof LeagueSchedule.Type

/** One day of a week where lineups are set a day at a time: how many games each side's lineup can start on it. */
export const LineupDay = Schema.Struct({
  label: Schema.String.annotate({ description: "The day, already formatted, as the games' own labels give it." }),
  day: IsoDate.annotate({ description: "The day itself, so two days can be told apart as consecutive." }),
  games: Schema.Int.annotate({ description: "Real games that day; 0 for a day inside the week with none." }),
  yours: Schema.Int.annotate({
    description:
      "Your players who can play that day — none in an injured slot or ruled out for it — as many as your lineup's slots seat.",
  }),
  theirs: Schema.Int.annotate({ description: "Your opponent's, counted the same way." }),
}).annotate({
  identifier: "LineupDay",
  description:
    "One day of a week where lineups are set a day at a time: how many games each side's lineup can start on it.",
})

export type LineupDay = typeof LineupDay.Type

/** The real games one fantasy week is made of, and the clubs with none in it. */
export const Slate = Schema.Struct({
  games: Schema.Array(Match).annotate({ description: "In kickoff order." }),
  byes: Schema.Array(Schema.String).annotate({
    description: "Clubs with no game that week, alphabetical; empty where every club plays, or none has played yet.",
  }),
  note: Schema.String.annotate({
    description: "One line on the slate as a whole, where it is not to be read as complete; empty for most.",
  }),
  lineup: Schema.Array(FixtureRun).annotate({
    description:
      "Your starters' matches that week, one week each, hardest first, where the competition rates its fixtures; empty elsewhere.",
  }),
  days: Schema.Array(LineupDay).annotate({
    description:
      "Each day of the week with games, in order, and the games each side's lineup can start on it, where lineups are set a day at a time; empty elsewhere.",
  }),
}).annotate({
  identifier: "Slate",
  description: "The real games one fantasy week is made of, and the clubs with none in it.",
})

export type Slate = typeof Slate.Type

/** One team in the league, addressable so its roster can be opened. */
export const TeamRef = Schema.Struct({
  team_id: Schema.String.annotate({ description: "Identifier this platform uses for a team, roster or entry." }),
  name: Schema.String,
  detail: Schema.String.annotate({ description: "Record, manager, or however the league identifies them." }),
  url: Schema.String.annotate({ description: "This team on its own platform, where there is such a page." }),
  is_mine: Schema.Boolean,
}).annotate({ identifier: "TeamRef", description: "One team in the league, addressable so its roster can be opened." })

export type TeamRef = typeof TeamRef.Type
