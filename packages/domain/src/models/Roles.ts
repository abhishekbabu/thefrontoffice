import { Schema } from "effect"
import { IsoDate } from "./Time"
import { Tone } from "./Values"

export const RoleDirection = Schema.Literals(["boosted", "behind", "leans"])

export type RoleDirection = typeof RoleDirection.Type

/** A hurt player's estimated return, with who estimated it, how firmly, and when. */
export const ExpectedReturn = Schema.Struct({
  day: Schema.NullOr(IsoDate).annotate({
    description: "The day the source expects him back; null where it gives none.",
  }),
  firm: Schema.Boolean.annotate({
    description: "Whether the source stands by the day: false with no day, or where its latest word leaves it open.",
  }),
  source: Schema.String.annotate({ description: "Who estimated it, by name: 'ESPN', 'FPL'." }),
  status: Schema.String.annotate({ description: "The source's own status for him: 'Out', 'Injured Reserve'." }),
  word: Schema.String.annotate({ description: "The source's latest word on him, as written." }),
  as_of: Schema.NullOr(IsoDate).annotate({ description: "The day the source last said it; null where it is undated." }),
  url: Schema.String.annotate({ description: "Where the word comes from, to open; empty where none." }),
}).annotate({
  identifier: "ExpectedReturn",
  description:
    "A hurt player's estimated return, with who estimated it, how firmly, and when.\n\nAn estimate rather than a fact: the day is the source's, a report's own word\ncan leave it open ('day-to-day', 'no timetable'), and an old estimate is\nworth less than a fresh one. All of that travels with the day, so nobody\nreads '~12 Dec' as settled.",
})

export type ExpectedReturn = typeof ExpectedReturn.Type

/** A teammate a player's role hangs on, and whether and when he plays. */
export const RoleTeammate = Schema.Struct({
  name: Schema.String,
  player_id: Schema.String.annotate({
    description: "His id on the league's platform, where he is one of its players; empty otherwise.",
  }),
  position: Schema.String,
  status: Schema.String.annotate({
    description: "His injury status in the platform's words: 'O', 'Q'. Empty when fit.",
  }),
  expected_return: Schema.NullOr(ExpectedReturn),
}).annotate({
  identifier: "RoleTeammate",
  description: "A teammate a player's role hangs on, and whether and when he plays.",
})

export type RoleTeammate = typeof RoleTeammate.Type

/** How a player's numbers move with teammates, read off the games they missed against the games they played. */
export const RoleDependence = Schema.Struct({
  direction: RoleDirection,
  teammates: Schema.Array(RoleTeammate).annotate({ description: "Who missed the same games together: usually one." }),
  back: Schema.Boolean.annotate({
    description: "Whether the teammates are due to play, so the figure beside them is the one that counts.",
  }),
  measure: Schema.String.annotate({ description: "What the figures count, a game: 'pts', 'fpts', 'PTS'." }),
  without: Schema.NullOr(Schema.Number).annotate({
    description: "His figure a game without them; null where none is read.",
  }),
  games: Schema.Int.annotate({ description: "His games without them." }),
  alongside: Schema.NullOr(Schema.Number).annotate({
    description: "His figure a game beside them; null where too few.",
  }),
  alongside_games: Schema.Int,
  label: Schema.String.annotate({ description: "The reading's heading: 'Without Brock Bowers (TE, O)'." }),
  figures: Schema.String.annotate({
    description: "Both sides as read, the one that counts first: '6.10/game in 3 games · 8.60 with'.",
  }),
  tone: Tone,
}).annotate({
  identifier: "RoleDependence",
  description:
    "How a player's numbers move with teammates, read off the games they missed against the games they played.\n\nA backup is picked up the day the starter ahead of him gets hurt; the\nseason already says whether the starter's work became his. This is that\nreading, typed: who, which way, the figures on each side and the games each\nrests on, and when the teammates are due back.",
})

export type RoleDependence = typeof RoleDependence.Type
