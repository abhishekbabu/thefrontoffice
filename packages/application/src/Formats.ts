import { Decision, MoveAction, taskId } from "@fo/domain"
import { Effect, Schema } from "effect"

/**
 * What the model is asked to write (`application/formats.py`): the answer
 * formats the engines hand to the `AnalysisModel`. Apart from the domain's
 * models because the model fills only its judgement, every field of these,
 * and the engine builds the domain's answer from what it wrote: a headline
 * figure is never a field the model could fill. Every description here is
 * read by the model, as the schema it is held to.
 */

const described = <S extends Schema.Top>(schema: S, description: string) => schema.annotate({ description })

/** A string the model may leave out, read as empty. */
const blank = (description: string) =>
  Schema.String.pipe(Schema.withDecodingDefaultKey(Effect.succeed(""))).annotate({ description })

export const MoveAnswer = Schema.Struct({
  action: described(MoveAction, "What to do with this player."),
  player: described(Schema.String, "Full player name as the platform spells it."),
  position: described(Schema.String, "Position or eligible slots, e.g. 'RB' or 'PG,SG'."),
  team: described(Schema.String, "Real-world team abbreviation, e.g. 'BUF' or 'LAL'."),
  metric: described(Schema.String, "The number that justifies this move, with its unit — '22.3 proj pts', '4 games left', '£8.5m, 6.2 xPts'."),
  rationale: described(Schema.String, "Why this move helps. Tactical and specific, no filler."),
  replaces: blank("Counterpart player being dropped, benched or transferred out. Empty when there is none."),
  replaces_rationale: blank("Why that counterpart is the right one to move."),
}).annotate({ identifier: "MoveAnswer", description: "One recommended action on one player." })
export type MoveAnswer = typeof MoveAnswer.Type

export const VerdictAnswer = Schema.Struct({
  task: described(Schema.String, `The item's id exactly as listed, e.g. '${taskId(1)}'.`),
  decision: described(
    Decision,
    "AGREE to make the move. OVERRULE when the role, matchup or news says otherwise. WAIT when it turns on news due before the deadline.",
  ),
  reason: described(
    Schema.String,
    "One sentence, grounded in role, matchup or news — never the projection alone, and never restating a figure the item already shows.",
  ),
}).annotate({ identifier: "VerdictAnswer", description: "The model's judgement on one computed to-do item." })
export type VerdictAnswer = typeof VerdictAnswer.Type

export const ScoutAnswer = Schema.Struct({
  situation: described(Schema.String, "Where the team stands: the matchup, the run of fixtures, the league position."),
  focus: described(
    Schema.Array(Schema.String),
    "What this week turns on — close categories, thin positions, players on a bye. Short labels, e.g. ['BLK', 'FG%'] or ['RB depth', 'QB bye'].",
  ),
  moves: described(Schema.Array(MoveAnswer), "Recommended moves, most valuable first — only those the to-do list does not already hold."),
  strategy: described(Schema.String, "One-sentence summary of the plan."),
  verdicts: Schema.Array(VerdictAnswer)
    .pipe(Schema.withDecodingDefaultKey(Effect.succeed([])))
    .annotate({ description: "Exactly one per to-do item, by its id. Empty when the prompt lists no to-do items." }),
}).annotate({ identifier: "ScoutAnswer", description: "The model's judgement of a week." })
export type ScoutAnswer = typeof ScoutAnswer.Type
