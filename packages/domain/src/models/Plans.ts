import { Schema } from "effect"
import { IsoDate } from "./Time"
import { RosterMove } from "./Week"

/** A move kept for its day, by the id it is removed with. */
export const PlannedMove = Schema.Struct({
  day: IsoDate.annotate({ description: "The day to make it: a day on the league's calendar, not an instant." }),
  drop_id: Schema.String.annotate({ description: "Who to let go, by the platform's id; empty where nobody goes." }),
  drop_name: Schema.String,
  add_id: Schema.String.annotate({ description: "Who to bring in, by the platform's id; empty where nobody comes." }),
  add_name: Schema.String,
  returning: Schema.String.annotate({
    description: "Whose return the day waits on, by name: 'Dennis Schröder'. Empty for a plain date.",
  }),
  move_id: Schema.String,
  void: Schema.String.annotate({
    description:
      "Why it can no longer be made as planned, read against the rosters each time it is listed: 'Austin Reaves is no longer on your roster'. Empty while it can, and once done; never kept.",
  }),
  done: Schema.NullOr(IsoDate).annotate({
    description:
      "The day it was seen made — from the decision log, or by the rosters on or after its day; null while it is not. Never kept.",
  }),
}).annotate({ identifier: "PlannedMove", description: "A move kept for its day, by the id it is removed with." })

export type PlannedMove = typeof PlannedMove.Type

/** A move to make on a day to come, as the page sends it: who goes, who comes, and why then. */
export const PlannedMoveDraft = Schema.Struct({
  day: IsoDate.annotate({ description: "The day to make it: a day on the league's calendar, not an instant." }),
  drop_id: Schema.optionalKey(
    Schema.String.annotate({ description: "Who to let go, by the platform's id; empty where nobody goes." }),
  ),
  drop_name: Schema.optionalKey(Schema.String),
  add_id: Schema.optionalKey(
    Schema.String.annotate({ description: "Who to bring in, by the platform's id; empty where nobody comes." }),
  ),
  add_name: Schema.optionalKey(Schema.String),
  returning: Schema.optionalKey(
    Schema.String.annotate({
      description: "Whose return the day waits on, by name: 'Dennis Schröder'. Empty for a plain date.",
    }),
  ),
}).annotate({
  identifier: "PlannedMoveDraft",
  description: "A move to make on a day to come, as the page sends it: who goes, who comes, and why then.",
})

export type PlannedMoveDraft = typeof PlannedMoveDraft.Type

/** Every move the manager has planned in one league, soonest first. */
export const RosterPlan = Schema.Struct({
  moves: Schema.Array(PlannedMove),
  move: RosterMove.annotate({
    description: "How the league brings a player in, which a planned add is: an add or claim, or a transfer.",
  }),
}).annotate({
  identifier: "RosterPlan",
  description: "Every move the manager has planned in one league, soonest first.",
})

export type RosterPlan = typeof RosterPlan.Type
