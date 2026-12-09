import { FplClient, FplError } from "@fo/platforms"
import { Effect, Option } from "effect"
import { freeTransfers, roster } from "./Rules"

/**
 * Which gameweek, and the squads in it (`premier_league/week.py`). The week
 * view itself stays with the Python app until its engine moves (Phase 3b).
 */

/**
 * The latest gameweek whose picks are published: FPL's own `is_current`,
 * which moves only at a deadline. Before the season no squad can be read.
 */
export const picked = Effect.gen(function* () {
  const current = yield* (yield* FplClient).currentGameweek
  if (Option.isNone(current)) return yield* new FplError({ detail: "Season not started; no squad yet." })
  return current.value
})

/**
 * Free transfers going into `upcoming`, from the history and the chips
 * spent. A chip list that will not load leaves the allowance unknowable, so
 * it falls back to the floor of one, never wrong in the manager's favour.
 */
export const allowance = Effect.fn("PremierLeague.allowance")(function* (entryId: number, upcoming: number) {
  const client = yield* FplClient
  const history = yield* client.history(entryId)
  const played = yield* client.chipsPlayed(entryId).pipe(
    Effect.map(Option.some),
    Effect.catch((error) => Effect.as(Effect.logWarning(`Counting one free transfer without the chips played: ${error.detail}`), Option.none())),
  )
  return Option.match(played, { onNone: () => 1, onSome: (chips) => freeTransfers(history, upcoming, chips) })
})

/** A manager's fifteen as they set them for `gameweek`. */
export const squadOf = Effect.fn("PremierLeague.squadOf")(function* (entryId: number, gameweek: number) {
  const client = yield* FplClient
  return roster(yield* client.squad(entryId, gameweek), yield* client.players)
})
