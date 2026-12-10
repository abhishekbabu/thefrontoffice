import type { Effect, Option } from "effect"
import type { Failure } from "./Errors"
import type { ItemState } from "./Kept"
import type { KeptForecast } from "./models/Accuracy"
import type { ScoutReport } from "./models/Answers"
import type { LoggedMove } from "./models/Decisions"
import type { PlannedMove } from "./models/Plans"

/**
 * The app's own records an engine reads and keeps (`domain/ports.py`'s
 * stores), each a scope at a time. A read never fails for what is kept no
 * longer reading: that is nothing kept. A write the server does not own the
 * scope of fails, and the engines that write on a read log it and go on, as
 * Python's do with a store that will not write.
 */

/** The manager's decisions about to-do items, by item key: `ItemStateStore`. */
export interface ItemStateStore {
  readonly states: (scope: string) => Effect.Effect<Readonly<Record<string, ItemState>>>
  readonly save: (scope: string, states: Readonly<Record<string, ItemState>>) => Effect.Effect<void, Failure>
}

/** A list of player ids a scope: untouchables, the watched. `PlayerListStore`. */
export interface PlayerListStore {
  readonly playerIds: (scope: string) => Effect.Effect<ReadonlyArray<string>>
  readonly save: (scope: string, ids: ReadonlyArray<string>) => Effect.Effect<void, Failure>
}

/** The moves planned for a later day: `RosterPlanStore`. */
export interface RosterPlanStore {
  readonly moves: (scope: string) => Effect.Effect<ReadonlyArray<PlannedMove>>
  readonly save: (scope: string, moves: ReadonlyArray<PlannedMove>) => Effect.Effect<void, Failure>
}

/** The moves suggested and made: `MoveStore`. */
export interface MoveStore {
  readonly moves: (scope: string) => Effect.Effect<ReadonlyArray<LoggedMove>>
  readonly save: (scope: string, moves: ReadonlyArray<LoggedMove>) => Effect.Effect<void, Failure>
}

/** Each week's chance as first forecast: `ForecastStore`. */
export interface ForecastStore {
  readonly forecasts: (scope: string) => Effect.Effect<ReadonlyArray<KeptForecast>>
  readonly scopes: Effect.Effect<ReadonlyArray<string>>
  readonly save: (scope: string, forecasts: ReadonlyArray<KeptForecast>) => Effect.Effect<void, Failure>
}

/** A league's judgment of its week, as kept: `Remembered[ScoutReport]`. */
export interface Judged {
  readonly answer: ScoutReport
  readonly inputs: string
  readonly answered_at: string
}

/** The kept judgments of each league's week, read only here: `AnswerStore` for `ScoutReport`. */
export interface JudgmentStore {
  readonly latest: (scope: string) => Effect.Effect<Option.Option<Judged>>
}

/** Every store an engine here reads or keeps. */
export interface Stores {
  readonly items: ItemStateStore
  readonly untouchables: PlayerListStore
  readonly watchlists: PlayerListStore
  readonly plans: RosterPlanStore
  readonly moves: MoveStore
  readonly forecasts: ForecastStore
  readonly judgments: JudgmentStore
}

/** What a kept thing is about: the kind, then the competition's registry key, then whose and of what. */
export const scope = (kind: string, competition: string, ...about: ReadonlyArray<string>): string =>
  [kind, competition, ...about].join(":")
