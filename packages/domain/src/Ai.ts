import { Context, type Effect, type Schema } from "effect"
import type { AiFailedError, AiKeyInvalidError, AiQuotaError, AiUnavailableError } from "./Errors"
import type { Action, MovePlayer } from "./models/Week"
import type { Stat } from "./models/Values"

/**
 * The language model the engines talk to (`AnalysisModel` in
 * `domain/ports.py`), and what a competition gives it to read
 * (`CompetitionContext`). Named as a capability rather than a vendor, so
 * nothing inward of `@fo/llm` names one.
 */

/** Every way a call to the model fails: no key, a refused key, a spent quota, or no usable answer. */
export type AiFailure = AiUnavailableError | AiKeyInvalidError | AiQuotaError | AiFailedError

/** One turn of a conversation: the person's, or the model's. */
export interface HistoryTurn {
  readonly role: "user" | "model"
  readonly text: string
}

/**
 * The model, as the engines call it. A strong model analyses and a fast one
 * parses: which is which is the adapter's, and the method says which job it is.
 * A conversation keeps its own history, resent every turn, so a later turn can
 * go to another provider.
 */
export class AnalysisModel extends Context.Service<
  AnalysisModel,
  {
    /** Whether a call can be made at all: read before offering anything that needs one. */
    readonly available: Effect.Effect<boolean>
    /** An analysis of `prompt`, by the strong model, held to `schema`. */
    readonly generateStructured: <A, I extends Readonly<Record<string, unknown>>>(prompt: string, schema: Schema.Codec<A, I>) => Effect.Effect<A, AiFailure>
    /** `text` put into `schema` by the fast model, as `instruction` says. */
    readonly structureText: <A, I extends Readonly<Record<string, unknown>>>(text: string, schema: Schema.Codec<A, I>, instruction: string) => Effect.Effect<A, AiFailure>
    /** The model's next turn after `history`, answering `message`; with web search where the model has it and `search` asks. */
    readonly reply: (history: ReadonlyArray<HistoryTurn>, message: string, search?: boolean) => Effect.Effect<string, AiFailure>
  }
>()("@fo/domain/AnalysisModel") {}

/**
 * A rendered prompt and the parts it was assembled from: the parts let a
 * follow-up conversation be briefed instead of resent the whole prompt.
 * `CompetitionContext` in `domain/models/answers.py`.
 */
export interface CompetitionContext {
  readonly prompt: string
  readonly situation: string
  readonly constraints: string
  readonly extra: string
  /** Each roster player's line in the prompt, by name, in the prompt's order. */
  readonly rosterLines: ReadonlyArray<readonly [string, string]>
  /** Each candidate's line in the prompt, by name, in the prompt's order. */
  readonly candidateLines: ReadonlyArray<readonly [string, string]>
  /** Exact figures for the report header, read from league state rather than written by the model. */
  readonly headline: ReadonlyArray<Stat>
  /** The to-do items the prompt lists, in order, so a verdict naming `taskId(n)` finds its item. */
  readonly tasks: ReadonlyArray<Action>
  /** What each player the prompt names is worth a game over the season, by name: what a suggested add is weighed on. */
  readonly worth: Readonly<Record<string, number>>
  /** Every player a to-do item already turns on, by name. */
  readonly listed: ReadonlySet<string>
  /** Every player a move could still name this week, by name; undefined where the competition does not say. */
  readonly movable?: ReadonlySet<string> | undefined
  /** Your players marked untouchable, by name. */
  readonly untouchable: ReadonlySet<string>
}

/** A context with nothing beyond its prompt, every other part empty: `CompetitionContext(prompt=…)`. */
export const context = (prompt: string, parts: Partial<CompetitionContext> = {}): CompetitionContext => ({
  prompt,
  situation: "",
  constraints: "",
  extra: "",
  rosterLines: [],
  candidateLines: [],
  headline: [],
  tasks: [],
  worth: {},
  listed: new Set(),
  untouchable: new Set(),
  ...parts,
})

/** How the prompt names the to-do item at `position` (from 1), and how a verdict refers back to it. */
export const taskId = (position: number): string => `T${position}`

/** 'IN: Chimere Dike (WR, LV; free agent) — Snap% 66%, Proj 9.88': how a model reads one player an item moves. */
export const movePlayerText = (player: MovePlayer): string => {
  const figures = player.figures.map((figure) => `${figure.label} ${figure.value}`).join(", ")
  const about = [player.position, player.team].filter((part) => part !== "").join(", ")
  return `${player.side.toUpperCase()}: ${player.name} (${about}${about !== "" ? "; " : ""}${player.held})` + (figures !== "" ? ` — ${figures}` : "")
}

/** What an item rests on, as a model reads it: each player it moves, then each line of evidence (`Action.lines`). */
export const actionLines = (action: Action): Array<string> => [
  ...action.players.map(movePlayerText),
  ...action.evidence.map((line) => `${line.label}: ${line.value}`),
]
