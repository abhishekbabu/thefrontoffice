/**
 * The players a manager singled out, per league: the untouchables
 * (`application/untouchables.py`), never dropped, traded or sold; and the
 * watched (`watchlist.py`), each an add on the to-do list once his role opens.
 *
 * Where one squad plays every league (FPL), marks are kept per squad, and
 * marks once kept per league are read with the squad's. Reading never writes.
 */
import { type Action, type Failure, Make, type PlayerDetail, Py, type RoleDependence, Stores } from "@fo/domain"
import { Effect } from "effect"

/** The segment a squad's scope carries, so a squad id never reads as a league id. */
export const SQUAD = "squad"

export const untouchableScope = (key: string, leagueId: string) => Stores.scope("untouchables", key, leagueId)

export const squadScope = (key: string, squadId: string) => Stores.scope("untouchables", key, SQUAD, squadId)

export const watchScope = (key: string, leagueId: string) => Stores.scope("watchlist", key, leagueId)

/** Players a league's watchlist holds: each is a drawer read on every week page. */
export const MAX_WATCHED = 12

/**
 * Where `leagueId`'s marks are kept, and what is kept there with any still
 * kept per league before its squad was: `UntouchableMarks._read`.
 */
export const untouchables = (store: Stores.PlayerListStore, key: string, leagueId: string, squad?: string) =>
  Effect.gen(function* () {
    if (squad === undefined) return yield* store.playerIds(untouchableScope(key, leagueId))
    const ids = yield* store.playerIds(squadScope(key, squad))
    const former = yield* store.playerIds(untouchableScope(key, leagueId))
    return [...ids, ...former.filter((pid) => !ids.includes(pid))]
  })

/**
 * Every untouchable, shown only where on the roster `held` reads, where it
 * reads one: a roster that will not load, or reads empty, hides nothing, and
 * nothing is deleted (`UntouchableMarks.listed`).
 */
export const listedUntouchables = (
  store: Stores.PlayerListStore,
  key: string,
  leagueId: string,
  squad: string | undefined,
  held: Effect.Effect<ReadonlyArray<string>, Failure>,
) =>
  Effect.gen(function* () {
    const ids = yield* untouchables(store, key, leagueId, squad)
    if (ids.length === 0) return { player_ids: ids }
    const roster = yield* held.pipe(
      Effect.catch((error) => Effect.as(Effect.logWarning(`${key}: showing every untouchable, the roster would not load: ${error.detail}`), [] as ReadonlyArray<string>)),
    )
    return { player_ids: roster.length > 0 ? ids.filter((pid) => roster.includes(pid)) : ids }
  })

/** The free agents starred in a league: `WatchedPlayers.listed`. */
export const watchlist = (store: Stores.PlayerListStore, key: string, leagueId: string) =>
  Effect.map(store.playerIds(watchScope(key, leagueId)), (ids) => ({ player_ids: ids }))

/** Whether his role is open now: he does more without a teammate, and that teammate is out. */
export const opened = (dependence: RoleDependence): boolean => dependence.direction === "boosted" && !dependence.back

/** 'Add Jalen Duren': watched, and his role open while the teammates it hangs on are out. */
export const watchedItem = (detail: PlayerDetail, role: RoleDependence, kind: "waiver" | "transfer"): Action => {
  const names = role.teammates.map((mate) => mate.name).join(" and ")
  const sorted = Py.sorted(role.teammates.map((mate) => mate.name), (name) => name)
  return Make.action({
    kind,
    urgency: "soon",
    key: `watch:${detail.player_id}:${sorted.join(":")}`,
    title: `Add ${detail.name}`,
    reason: `Streamer: watched, and his role is open while ${names} ${role.teammates.length === 1 ? "is" : "are"} out. ${role.label}: ${role.figures}.`,
    player_id: detail.player_id,
    pickup: "streamer",
  })
}

/**
 * An add for each watched player nobody holds whose role is open now,
 * leaving out those in `skip`: `WatchedPlayers.items`. A drawer that will not
 * load leaves its player out, not the week.
 */
export const watchedItems = (
  store: Stores.PlayerListStore,
  key: string,
  leagueId: string,
  player: (leagueId: string, playerId: string) => Effect.Effect<PlayerDetail, Failure>,
  kind: "waiver" | "transfer",
  skip: ReadonlySet<string>,
) =>
  Effect.gen(function* () {
    const found: Array<Action> = []
    for (const pid of yield* store.playerIds(watchScope(key, leagueId))) {
      if (skip.has(pid)) continue
      const detail = yield* Effect.result(player(leagueId, pid))
      if (detail._tag === "Failure") {
        yield* Effect.logWarning(`Leaving watched player ${pid} off the to-do list: ${detail.failure.detail}`)
        continue
      }
      const role = detail.success.dependences.find(opened)
      if (detail.success.available && role !== undefined) found.push(watchedItem(detail.success, role, kind))
    }
    return found
  })
