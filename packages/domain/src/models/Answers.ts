import { Schema } from "effect"
import { Instant } from "./Time"
import { Stat } from "./Values"
import { Action, Move } from "./Week"

export const WireDecision = Schema.Literals(["ADD", "WATCH", "PASS"])

export type WireDecision = typeof WireDecision.Type

/** A scouting report for any competition: the model's judgement, with the week's own figures and items. */
export const ScoutReport = Schema.Struct({
  situation: Schema.String,
  focus: Schema.Array(Schema.String),
  moves: Schema.Array(Move),
  strategy: Schema.String,
  tasks: Schema.Array(Action).annotate({ description: "The to-do items as computed, each carrying its verdict." }),
  headline: Schema.Array(Stat).annotate({
    description: "Figures read straight from the platform, never written by the model.",
  }),
}).annotate({
  identifier: "ScoutReport",
  description:
    "A scouting report for any competition: the model's judgement, with the week's own figures and items.\n\nThe first four fields are what the model wrote, as `ScoutAnswer` in\n`application/formats.py` describes them to it; the engine adds what it\ndoes not get to write, so nothing here asks it to leave a field alone.",
})

export type ScoutReport = typeof ScoutReport.Type

/** A league's kept judgment of its week, as the week page reads it back. */
export const Judgment = Schema.Struct({
  answer: ScoutReport,
  inputs: Schema.String.annotate({
    description: "A digest of what the answer was given; a fresh ask compares against it.",
  }),
  answered_at: Instant,
  due: Schema.Boolean.annotate({
    description:
      "Whether the week has moved on far enough to judge it again unasked: the to-do list holds an item this judgment never saw or has lost one it judged — a new week, or a list now empty — or what it was given has changed and it is over twelve hours old.",
  }),
  stale: Schema.Boolean.annotate({
    description:
      "Whether it judged another version of the to-do list than the one now: an item added, gone or reworded since (`Action.fingerprint`). Its suggestions are then about a list that no longer exists.",
  }),
}).annotate({
  identifier: "Judgment",
  description: "A league's kept judgment of its week, as the week page reads it back.",
})

export type Judgment = typeof Judgment.Type

/** The model's call on one available player, shown on his row. */
export const PlayerCall = Schema.Struct({
  player_id: Schema.String,
  decision: WireDecision,
  drop: Schema.String,
  reason: Schema.String,
  judged_at: Schema.NullOr(Instant).annotate({ description: "When the call was made." }),
  stale: Schema.Boolean.annotate({ description: "Whether the player's situation has changed since the call." }),
}).annotate({
  identifier: "PlayerCall",
  description:
    "The model's call on one available player, shown on his row.\n\nWhat the model writes is `CallAnswer`, in `application/formats.py`; the\nengine adds when it was made and whether it still stands.",
})

export type PlayerCall = typeof PlayerCall.Type

/** Something on screen a question is asked with: one to-do item, by its key, one player, or one page. */
export const Subject = Schema.Struct({
  kind: Schema.Literals(["task", "player", "page"]),
  key: Schema.String.annotate({
    description:
      "The to-do item's key, the player's id, or one of ('today', 'roster', 'players', 'trades', 'standings', 'schedule', 'activity', 'fixtures', 'compare').",
  }),
}).annotate({
  identifier: "Subject",
  description:
    "Something on screen a question is asked with: one to-do item, by its key, one player, or one page.\n\nNaming the thing is what lets the conversation be briefed on that thing\nand not the whole league.",
})

export type Subject = typeof Subject.Type
