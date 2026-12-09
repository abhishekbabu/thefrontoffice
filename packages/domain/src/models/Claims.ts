import { Schema } from "effect"
import { IsoDate } from "./Time"
import { Tone } from "./Values"

/** A player on waivers: claimed rather than added, so he is yours only once the claim clears. */
export const ClaimWindow = Schema.Struct({
  player_id: Schema.String,
  clears: IsoDate.annotate({
    description: "The day the claim goes through, on the league's clock: he can play from it.",
  }),
  missed: Schema.Int.annotate({
    description: "His games before it clears: the ones a claim made now comes too late for.",
  }),
  plays_before: Schema.Boolean.annotate({
    description: "Whether he plays before the claim clears, so a claim misses at least one of his games.",
  }),
  label: Schema.String.annotate({
    description: "'Clears Wed 25 Nov', then '· misses 2 games' where it comes too late for some of his.",
  }),
  tone: Tone.annotate({
    description: "'warning' where a claim misses some of his games; neutral where it clears in time for all of them.",
  }),
}).annotate({
  identifier: "ClaimWindow",
  description:
    "A player on waivers: claimed rather than added, so he is yours only once the claim clears.\n\nOnly a player a claim must wait on has one. A free agent added at once has\nnone, and nor does a game with no waivers at all.",
})

export type ClaimWindow = typeof ClaimWindow.Type
