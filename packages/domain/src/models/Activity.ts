import { Schema } from "effect"
import { Instant } from "./Time"

/** One player a league move moved: who, and which way, for which team. */
export const ActivityMove = Schema.Struct({
  player_id: Schema.String.annotate({
    description: "Identifier this platform uses for the player, so his page opens; empty for FAAB a trade moved.",
  }),
  player: Schema.String,
  position: Schema.String,
  team: Schema.String.annotate({ description: "His real-world club." }),
  change: Schema.Literals(["added", "dropped"]),
  manager: Schema.String.annotate({ description: "Whose roster gained or lost him: two in a trade." }),
  team_id: Schema.String.annotate({
    description: "The same team by the platform's identifier, as a table row carries it; empty where unknown.",
  }),
}).annotate({
  identifier: "ActivityMove",
  description: "One player a league move moved: who, and which way, for which team.",
})

export type ActivityMove = typeof ActivityMove.Type

/** One thing somebody in the league did. */
export const ActivityRow = Schema.Struct({
  when: Schema.String.annotate({ description: "Already formatted; a raw epoch is not a date." }),
  who: Schema.String.annotate({ description: "The manager, not the roster id." }),
  what: Schema.String.annotate({ description: "Add, drop, trade, waiver — in the platform's own vocabulary." }),
  detail: Schema.String.annotate({ description: "The players involved." }),
  is_mine: Schema.Boolean,
  is_opponent: Schema.Boolean,
  moves: Schema.Array(ActivityMove).annotate({
    description: "Each player it moved, for the move's own page. Empty where unknown.",
  }),
  bid: Schema.String.annotate({ description: "What a waiver claim was won with, already formatted; empty for none." }),
  bid_value: Schema.NullOr(Schema.Int).annotate({
    description:
      "A blind bid's winning amount as a whole number, $0 included, to count across moves; null for a move no bid decided.",
  }),
  at: Schema.NullOr(Instant).annotate({
    description: "When it happened, aware UTC, to measure time between moves; null where unknown.",
  }),
}).annotate({ identifier: "ActivityRow", description: "One thing somebody in the league did." })

export type ActivityRow = typeof ActivityRow.Type
