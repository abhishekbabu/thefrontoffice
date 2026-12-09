import { Schema } from "effect"
import { MoveBudget } from "./Moves"
import { PlayerCard } from "./Players"
import { Action } from "./Week"

/** One window onto a player list, and how much there is to page through. */
export const PlayerPage = Schema.Struct({
  players: Schema.Array(PlayerCard),
  total: Schema.Int.annotate({ description: "Rows matching the filters, before the window." }),
  offset: Schema.Int,
  limit: Schema.Int.annotate({ description: "The window's size, which the next page steps by." }),
  positions: Schema.Array(Schema.String).annotate({
    description: "Every position in the unfiltered pool, so a filter can be offered without guessing.",
  }),
  views: Schema.Array(Schema.String).annotate({
    description: "Other lists of the pool the competition offers, by name: 'Trending', 'IR'. Empty where none.",
  }),
  hints: Schema.Record(Schema.String, Schema.String).annotate({
    description: "What a column measures, by its heading, where the heading alone would mislead: said on hover.",
  }),
  budget: Schema.Array(MoveBudget).annotate({
    description: "What the league rations adding one of them by, as it stands: empty where it rations nothing.",
  }),
  watchable: Schema.Boolean.annotate({
    description: "Whether these are players nobody holds, each of whom can be starred to watch for a role opening.",
  }),
  picks: Schema.Array(Action).annotate({
    description:
      "On a wire ranked by your needs ('needs'): the to-do list's adds, in its order, whose players lead the page — each with the drop it makes. Empty otherwise.",
  }),
  punted: Schema.Array(Schema.String).annotate({
    description: "The categories the league's build punts, which a wire ranked by your needs leaves out of them.",
  }),
}).annotate({
  identifier: "PlayerPage",
  description: "One window onto a player list, and how much there is to page through.",
})

export type PlayerPage = typeof PlayerPage.Type
