/**
 * What every read of the week keeps (`application/decisions.py`, the
 * forecast half of `accuracy.py`): the moves its to-do list suggests, each
 * dated once the roster shows it made; and the week's chance as first
 * forecast. A keep that fails, as one the Python app writes does here, is
 * logged and dropped: the week is read either way.
 */
import { type Action, type KeptForecast, type LoggedMove, type MovedPlayer, type OutcomePort, Py, type Side, type Simulation, type Stat, Stores } from "@fo/domain"
import { DateTime, Effect } from "effect"

/** The moves a roster shows made: who starts, who is held. */
export const TRACKED: ReadonlySet<string> = new Set(["lineup", "waiver", "transfer"])

/** Made moves kept per league, newest. */
export const KEPT_MOVES = 50

/** Weeks of forecasts kept per league, newest. */
export const KEPT_WEEKS = 60

export const logScope = (key: string, leagueId: string) => Stores.scope("moves", key, leagueId)

export const forecastScope = (key: string, leagueId: string) => Stores.scope("forecasts", key, leagueId)

/** An aware UTC instant as Pydantic writes one: `2026-12-10T09:30:00.123000Z`, the fraction dropped where nought. */
export const wire = (at: DateTime.Utc): string => {
  const text = DateTime.formatIso(at)
  const [whole = text, fraction = ""] = text.slice(0, -1).split(".")
  const micros = fraction.replace(/0+$/, "") === "" ? "" : `.${fraction.padEnd(6, "0")}`
  return `${whole}${micros}Z`
}

const rows = (side: Side) => [...side.lineup, ...side.bench, ...side.reserve]

/** The ids `side` starts, and every id it holds. */
const held = (side: Side) => {
  const lineup = new Set(side.lineup.flatMap((row) => (row.player_id !== "" ? [row.player_id] : [])))
  const all = new Set([...lineup, ...[...side.bench, ...side.reserve].flatMap((row) => (row.player_id !== "" ? [row.player_id] : []))])
  return [lineup, all] as const
}

/** Whether `side` shows `move` made: everyone it brings in there, nobody it takes out. */
export const made = (move: Pick<LoggedMove, "kind" | "into" | "out">, side: Side): boolean => {
  const [lineup, all] = held(side)
  const among = move.kind === "lineup" ? lineup : all
  return move.into.every((p) => among.has(p.player_id)) && !move.out.some((p) => among.has(p.player_id))
}

/** `action` as a move to watch for; none for one a roster cannot show made. */
export const suggested = (action: Action, side: Side, now: string): LoggedMove | undefined => {
  if (!TRACKED.has(action.kind) || action.key === "" || action.player_id === "") return undefined
  // A waiver add names the starter it would replace only to say where he plays: who leaves is the drop.
  const leaving = action.kind === "waiver" ? action.drop : action.replaces
  const names = new Map(rows(side).map((row) => [row.player_id, row.player] as const))
  for (const player of action.players) names.set(player.player_id, player.name)
  return {
    key: action.key,
    kind: action.kind as LoggedMove["kind"],
    title: action.title,
    reason: action.reason,
    verdict: action.verdict,
    win_change: action.win_change,
    pickup: action.pickup,
    swings: action.swings,
    into: [{ player_id: action.player_id, name: names.get(action.player_id) ?? "" }],
    out: leaving !== "" ? [{ player_id: leaving, name: names.get(leaving) ?? "" }] : [],
    suggested_at: now,
    made_at: null,
    week: null,
    outcome: [],
  }
}

const named = (players: ReadonlyArray<MovedPlayer>, names: ReadonlyMap<string, string>) =>
  players.map((p) => (p.name !== "" ? p : { ...p, name: names.get(p.player_id) ?? "" }))

/** Date every pending move `side` shows made, and keep what `actions` suggests now as pending: `DecisionLog.observe`. */
export const observeMoves = (store: Stores.MoveStore, key: string, leagueId: string, actions: ReadonlyArray<Action>, side: Side, week: number | null) =>
  Effect.gen(function* () {
    const where = logScope(key, leagueId)
    const kept = yield* store.moves(where)
    const now = wire(yield* DateTime.now)
    const done = kept.filter((m) => m.made_at !== null)
    const pending = new Map(kept.filter((m) => m.made_at === null).map((m) => [m.key, m] as const))
    const names = new Map(rows(side).map((row) => [row.player_id, row.player] as const))
    const newly = [...pending.values()].filter((m) => made(m, side)).map((m) => ({ ...m, made_at: now, week, into: named(m.into, names) }))
    const newlyKeys = new Set(newly.map((m) => m.key))
    const listed: Array<LoggedMove> = []
    for (const action of actions) {
      const move = suggested(action, side, now)
      if (move === undefined || newlyKeys.has(move.key) || made(move, side)) continue
      const first = pending.get(move.key)
      // Its reasoning as it last read, from when it was first suggested.
      listed.push(first !== undefined ? { ...move, suggested_at: first.suggested_at } : move)
    }
    if (newly.length > 0 || listed.length > 0 || pending.size > 0) {
      yield* store.save(where, [...[...done, ...newly].slice(-KEPT_MOVES), ...listed])
    }
  }).pipe(Effect.catch((error) => Effect.logWarning(`Not logging this week's moves: ${error.detail}`)))

/** Every move the manager made of those suggested, newest first: `DecisionLog.made`. */
export const madeMoves = (store: Stores.MoveStore, key: string, leagueId: string) =>
  Effect.map(store.moves(logScope(key, leagueId)), (moves) =>
    Py.sorted(
      moves.filter((m) => m.made_at !== null),
      (m) => DateTime.toEpochMillis(DateTime.makeUnsafe(m.made_at ?? m.suggested_at)),
      true,
    ),
  )

/**
 * Each move with what every player it moved has scored since its round, as it
 * was where that cannot be read: one read per round moves were made in.
 */
export const withOutcomes = (moves: ReadonlyArray<LoggedMove>, port: OutcomePort, leagueId: string) =>
  Effect.gen(function* () {
    const rounds = Py.sorted(new Set(moves.flatMap((m) => (m.week === null ? [] : [m.week]))), (week) => week)
    const scored = new Map<number, Readonly<Record<string, Stat>>>()
    for (const week of rounds) {
      const ids = Py.sorted(
        new Set(moves.filter((m) => m.week === week).flatMap((m) => [...m.into, ...m.out].map((p) => p.player_id))),
        (id) => id,
      )
      const found = yield* Effect.result(port.scoredSince(leagueId, ids, week))
      if (found._tag === "Success") scored.set(week, found.success)
      else yield* Effect.logWarning(`Showing the moves of round ${week} without how they went: ${found.failure.detail}`)
    }
    return moves.map((m): LoggedMove => {
      const since = m.week === null ? {} : (scored.get(m.week) ?? {})
      const lines = (
        [
          ["In", m.into],
          ["Out", m.out],
        ] as const
      ).flatMap(([side, players]) =>
        players.flatMap((p) => {
          const stat = since[p.player_id]
          return stat === undefined ? [] : [{ ...stat, label: `${side} · ${p.name || p.player_id}` }]
        }),
      )
      return { ...m, outcome: lines }
    })
  })

/**
 * Keep `forecast` as `week`'s where none is kept for it yet and its schedule
 * is final, noting whether any of the week had been played: `ForecastLog.observe`.
 */
export const observeForecast = (
  store: Stores.ForecastStore,
  key: string,
  leagueId: string,
  week: number,
  forecast: Simulation.Forecast,
  begun: boolean,
) =>
  Effect.gen(function* () {
    if (forecast.provisional) return
    const where = forecastScope(key, leagueId)
    const kept = yield* store.forecasts(where)
    if (kept.some((f) => f.week === week)) return
    const found: KeptForecast = {
      week,
      win: forecast.win,
      categories: forecast.categories,
      at: wire(yield* DateTime.now),
      result: null,
      category_results: {},
      begun,
      replayed: false,
    }
    yield* store.save(where, [...kept, found].slice(-KEPT_WEEKS))
  }).pipe(Effect.catch((error) => Effect.logWarning(`Not keeping week ${week}'s forecast: ${error.detail}`)))
