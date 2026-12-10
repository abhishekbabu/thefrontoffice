/**
 * What the manager and the model have said about the week's to-do items
 * (`application/items.py`, the verdict half of `scouting.py`): each item
 * marked by the manager's decision on it, and carrying the last verdict given
 * on the item with its key, stale where it reads differently now.
 */
import { type Action, type ItemMark, type ItemState, Stores, type TaskVerdict } from "@fo/domain"
import { DateTime, Effect, Option } from "effect"
import { losing, signedPercent } from "./Forecasting"

/** Where one league's decisions are kept, under the competition's registry key. */
export const itemScope = (key: string, leagueId: string) => Stores.scope("items", key, leagueId)

/** Where a league's judgment of its week is kept. */
export const scoutScope = (key: string, leagueId: string) => Stores.scope("scout", key, leagueId)

/**
 * What `state` makes of an item that reads as `fingerprint` at `now`: a
 * snooze still running hides it, a dismissal hides it only while it reads as
 * it did, and one that has changed since comes back, saying so.
 */
export const mark = (fingerprint: string, state: ItemState, now: DateTime.Utc): ItemMark => {
  const until = state.snoozed_until ?? null
  if (until !== null && DateTime.isGreaterThan(DateTime.makeUnsafe(until), now)) {
    return { hidden: "snoozed", snoozed_until: until, resurfaced: false }
  }
  const dismissed = state.dismissed_as ?? ""
  if (dismissed !== "" && dismissed === fingerprint) return { hidden: "dismissed", snoozed_until: null, resurfaced: false }
  return { hidden: null, snoozed_until: null, resurfaced: dismissed !== "" }
}

/** Every item, in order, marked by what the manager decided about it. */
export const applyDecisions = (
  actions: ReadonlyArray<Action>,
  states: Readonly<Record<string, ItemState>>,
  now: DateTime.Utc,
): Array<Action> =>
  actions.map((action) => {
    const state = action.key !== "" ? states[action.key] : undefined
    return state === undefined ? action : { ...action, mark: mark(action.fingerprint, state, now) }
  })

/** `items`'s decisions in `leagueId` applied to `actions`: `ItemDecisions.apply`. */
export const decided = (store: Stores.ItemStateStore, key: string, leagueId: string, actions: ReadonlyArray<Action>) =>
  Effect.gen(function* () {
    const states = yield* store.states(itemScope(key, leagueId))
    return applyDecisions(actions, states, yield* DateTime.now)
  })

/**
 * `verdict`, unless it agrees to a move the engine prices at a loss: then
 * overruled, by the engine's own figure. The model judges; it does not outvote the odds.
 */
export const overruled = (task: Action, verdict: TaskVerdict | null): TaskVerdict | null => {
  if (verdict === null || verdict.decision !== "AGREE" || !losing(task)) return verdict
  return { ...verdict, decision: "OVERRULE", reason: `The week's odds price it at ${signedPercent(task.win_change ?? 0)} to win.` }
}

/** Each item with the verdict last given on the item with its key, marked stale where it reads differently now. */
export const withVerdicts = (actions: ReadonlyArray<Action>, judged: Option.Option<Stores.Judged>): Array<Action> => {
  if (Option.isNone(judged)) return [...actions]
  const then = new Map(judged.value.answer.tasks.filter((task) => task.key !== "" && task.verdict !== null).map((task) => [task.key, task]))
  return actions.map((action) => {
    const earlier = then.get(action.key)
    return earlier === undefined
      ? action
      : { ...action, verdict: overruled(action, earlier.verdict), stale: earlier.fingerprint !== action.fingerprint }
  })
}
