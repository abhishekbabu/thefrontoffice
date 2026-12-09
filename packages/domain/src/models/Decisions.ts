import { Schema } from "effect"
import { Instant } from "./Time"
import { Pickup } from "./Players"
import { Stat } from "./Values"
import { ActionKind, TaskVerdict } from "./Week"

/** One player a move brought in or took out. */
export const MovedPlayer = Schema.Struct({
  player_id: Schema.String,
  name: Schema.String.annotate({ description: "As the league named him when the move was seen; empty where unknown." }),
}).annotate({ identifier: "MovedPlayer", description: "One player a move brought in or took out." })

export type MovedPlayer = typeof MovedPlayer.Type

/** A to-do item the manager acted on, kept as it read when suggested, with what has happened since. */
export const LoggedMove = Schema.Struct({
  key: Schema.String.annotate({ description: "The to-do item's key: which decision it was." }),
  kind: ActionKind,
  title: Schema.String,
  reason: Schema.String.annotate({ description: "Why, as the item said it the last time it was listed." }),
  verdict: Schema.NullOr(TaskVerdict).annotate({ description: "The model's call on it then, where it made one." }),
  win_change: Schema.NullOr(Schema.Number).annotate({
    description: "What it did to the week's chance then, where priced.",
  }),
  pickup: Schema.NullOr(Pickup).annotate({ description: "For an add, what he was added for: streamer or keeper." }),
  swings: Schema.Array(Schema.String).annotate({
    description: "The categories the week is won on that it was to push your way.",
  }),
  into: Schema.Array(MovedPlayer).annotate({ description: "Who it starts or adds." }),
  out: Schema.Array(MovedPlayer).annotate({ description: "Who it benches, drops or sells." }),
  suggested_at: Instant.annotate({ description: "When it was first listed, aware UTC." }),
  made_at: Schema.NullOr(Instant).annotate({
    description: "When the league was first seen with it made; None while pending.",
  }),
  week: Schema.NullOr(Schema.Int).annotate({ description: "The round it was made in, where the league numbers them." }),
  outcome: Schema.Array(Stat).annotate({
    description:
      "What each player it moved has scored since, in the league's own scoring, in then out: '38.4 pts in 3 games'. Empty where the competition cannot say, and until anything is played.",
  }),
}).annotate({
  identifier: "LoggedMove",
  description:
    "A to-do item the manager acted on, kept as it read when suggested, with what has happened since.\n\nPending until the league shows it made — the player in, the other out — then dated and kept for the season.",
})

export type LoggedMove = typeof LoggedMove.Type
