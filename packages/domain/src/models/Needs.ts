import { Schema } from "effect"
import { ContestFormat } from "./Contest"
import { PlayerRef } from "./Players"

/** One team's needs, read against the rest of the league. */
export const TeamNeeds = Schema.Struct({
  team_id: Schema.String,
  team: Schema.String,
  is_mine: Schema.Boolean,
  format: ContestFormat,
  weak: Schema.Array(Schema.String).annotate({
    description: "The categories, or positions, it sits furthest below the league in, weakest first.",
  }),
  spare: Schema.Array(Schema.String).annotate({
    description: "Those it sits furthest above the league in, strongest first: what it can give up.",
  }),
  fewer_wins: Schema.Array(Schema.String).annotate({
    description:
      "The categories the league awards to whoever has less of them — turnovers — so a player helps by putting up less. Empty in a points league.",
  }),
  crunch: Schema.Array(PlayerRef).annotate({
    description: "Players due back soon from an injured slot with no open spot to return to; `detail` says when.",
  }),
}).annotate({
  identifier: "TeamNeeds",
  description:
    "One team's needs, read against the rest of the league.\n\nKeyed on the scoring format, never the sport: in a categories league the\nmargins are categories; in a points league they are the lineup's positions.",
})

export type TeamNeeds = typeof TeamNeeds.Type
