import { Schema } from "effect"

/** Starring one player, or clearing his star, as the page sends it. */
export const WatchMark = Schema.Struct({
  player_id: Schema.String.check(Schema.isMinLength(1)),
  watched: Schema.Boolean,
}).annotate({
  identifier: "WatchMark",
  description: "Starring one player, or clearing his star, as the page sends it.",
})

export type WatchMark = typeof WatchMark.Type

/** The players the manager starred on the wire, by id, in the order starred. */
export const Watchlist = Schema.Struct({
  player_ids: Schema.Array(Schema.String),
}).annotate({
  identifier: "Watchlist",
  description: "The players the manager starred on the wire, by id, in the order starred.",
})

export type Watchlist = typeof Watchlist.Type
