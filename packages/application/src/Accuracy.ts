/**
 * How good the app's calls have been (`application/accuracy.py`, with
 * `domain/models/accuracy.py`, `calibration.py` and `application/replays.py`):
 * each week's chance read against its result, the streamers and price calls
 * against what followed, the projection source against what was scored, and
 * the finished weeks replayed after the fact where no call was kept before
 * them. What it settles and replays it keeps; a keep this server does not own
 * is logged and the page read either way, since the Python app keeps them too.
 */
import {
  type Accuracy,
  type Calibration,
  type CalibrationBucket,
  type CallGrade,
  type Drift,
  type Failure,
  type GradedCall,
  type KeptForecast,
  type KeptMarketCall,
  type LoggedMove,
  type MarketRead,
  type Played,
  type ProjectionErrors,
  type ProjectionMiss,
  Py,
  type Simulation,
  Stores,
  type WeekResult,
  type CategoryLine,
} from "@fo/domain"
import { DateTime, Effect, Option } from "effect"
import * as Forecasting from "./Forecasting"
import * as Logs from "./Logs"
import { result } from "./Results"

/** How far apart the chances are bucketed: '20–30%'. */
export const WIDTH = 0.1
/** Settled weeks below which one league's calibration is too thin to read alone, and every league's is pooled. */
export const THIN = 10
/** A bucket's rate is off where it strays past one standard error, and never by less than this. */
export const TOLERANCE = 0.05
/** Draws a replayed matchup is played over. */
export const REPLAY_SIMULATIONS = 2_000
/** How long after a price is called it is graded. */
export const MARKET_WAIT_DAYS = 28

const RESULT: Readonly<Record<WeekResult["outcome"], number>> = { won: 1, drawn: 0.5, lost: 0 }
const LEAD: Readonly<Record<string, number>> = { mine: 1, even: 0.5, theirs: 0 }

const instant = (text: string) => DateTime.toEpochMillis(DateTime.makeUnsafe(text))

// ── calibration (`domain/models/calibration.py`) ────────────────────────────

export const driftOf = (predicted: number, won: number, variance: number, count: number): Drift => {
  const band = Math.max(count ? Math.sqrt(variance) / count : 1, TOLERANCE)
  return won - predicted > band ? "low" : predicted - won > band ? "high" : "right"
}

/** Chances against results, scored and bucketed `width` apart by the chance given. */
export const calibration = (called: ReadonlyArray<readonly [number, number]>, width = WIDTH): Calibration => {
  if (called.length === 0) return { matchups: 0, brier: 0, buckets: [], drift: null }
  const edges = Py.round(1 / width)
  const buckets: Array<CalibrationBucket> = []
  for (let step = 0; step < edges; step++) {
    const low = Py.round(step * width, 9)
    const high = Py.round((step + 1) * width, 9)
    const inside = called.filter(([c]) => (low <= c && c < high) || (step === edges - 1 && c >= high))
    if (inside.length === 0) continue
    const predicted = Py.sum(inside.map(([c]) => c)) / inside.length
    const won = Py.sum(inside.map(([, o]) => o)) / inside.length
    buckets.push({ low, high, matchups: inside.length, predicted, won, drift: driftOf(predicted, won, inside.length * predicted * (1 - predicted), inside.length) })
  }
  const matchups = called.length
  const predicted = Py.sum(buckets.map((b) => b.predicted * b.matchups)) / matchups
  const won = Py.sum(buckets.map((b) => b.won * b.matchups)) / matchups
  const variance = Py.sum(buckets.map((b) => b.matchups * b.predicted * (1 - b.predicted)))
  return { matchups, brier: Py.sum(called.map(([c, o]) => (c - o) ** 2)) / matchups, buckets, drift: driftOf(predicted, won, variance, matchups) }
}

// ── the record (`domain/models/accuracy.py`) ───────────────────────────────

/** A forecast with the week's result, and each category's it gave a chance on. */
export const settled = (kept: KeptForecast, week: WeekResult, lines: ReadonlyArray<CategoryLine>): KeptForecast => ({
  ...kept,
  result: RESULT[week.outcome],
  category_results: Object.fromEntries(
    lines.flatMap((line) => (line.lead !== null && line.name in kept.categories ? [[line.name, LEAD[line.lead]!] as const] : [])),
  ),
})

/** Each week's chance as the record reads it, oldest first: the call kept before the week began, else its replay. */
export const weekHistory = (kept: ReadonlyArray<KeptForecast>, replayed: ReadonlyArray<KeptForecast>): Array<KeptForecast> => {
  const calls = new Map(kept.map((f) => [f.week, f] as const))
  const replays = new Map(replayed.map((f) => [f.week, f] as const))
  const found: Array<KeptForecast> = []
  for (const week of [...new Set([...calls.keys(), ...replays.keys()])].sort((a, b) => a - b)) {
    const call = calls.get(week)
    const replay = replays.get(week)
    if (call !== undefined && (call.begun !== true || replay === undefined)) found.push(call)
    else if (replay !== undefined) found.push(replay)
  }
  return found
}

export const calibrateWeeks = (kept: ReadonlyArray<KeptForecast>): Calibration =>
  calibration(kept.flatMap((f) => (f.result === null ? [] : [[f.win, f.result] as const])))

export const calibrateCategories = (kept: ReadonlyArray<KeptForecast>): Calibration | null =>
  kept.some((f) => Object.keys(f.categories).length > 0)
    ? calibration(
        kept.flatMap((f) =>
          Object.entries(f.category_results).flatMap(([name, won]) => (name in f.categories ? [[f.categories[name]!, won] as const] : [])),
        ),
      )
    : null

/** Each streamer added, against the week it was for; ungraded until that week is settled. */
export const gradeStreamers = (moves: ReadonlyArray<LoggedMove>, kept: ReadonlyArray<KeptForecast>): Array<GradedCall> => {
  const weeks = new Map(kept.map((f) => [f.week, f] as const))
  return moves.flatMap((move) => {
    if (move.pickup !== "streamer" || move.made_at === null) return []
    const found = move.week !== null ? weeks.get(move.week) : undefined
    const won = move.swings.filter((c) => found !== undefined && found.category_results[c] === 1)
    const hit = found !== undefined && found.result !== null ? (move.swings.length > 0 ? won.length > 0 : found.result === 1) : null
    return [{ kind: "streamer" as const, title: move.title, week: move.week, at: move.made_at, hit, categories: won, since: null, measure: null }]
  })
}

/** Each price called, against his figure four weeks later: a sell right where it fell, a buy where it rose. */
export const gradeMarket = (calls: ReadonlyArray<KeptMarketCall>): Array<GradedCall> =>
  calls.flatMap((kept) => {
    if (kept.call === "hold") return []
    const later = kept.later ?? null
    const since = later !== null ? later - kept.then : null
    const hit = since === null ? null : kept.call === "sell_high" ? since < 0 : since > 0
    return [
      {
        kind: "market" as const,
        title: `${kept.call === "sell_high" ? "Sell" : "Buy"} ${kept.player}`,
        week: null,
        at: kept.at,
        hit,
        categories: [],
        since,
        measure: kept.measure === "pts" ? ("points" as const) : ("value" as const),
      },
    ]
  })

/** Each kind of call made, counted, in the order kinds first appear. */
export const grades = (calls: ReadonlyArray<GradedCall>): Array<CallGrade> =>
  [...new Set(calls.map((c) => c.kind))].map((kind) => ({
    kind,
    made: calls.filter((c) => c.kind === kind).length,
    graded: calls.filter((c) => c.kind === kind && c.hit !== null).length,
    hits: calls.filter((c) => c.kind === kind && c.hit === true).length,
  }))

/** How far projections landed from what was scored, on average, and which way: scored over projected less one. */
export const missAndLean = (games: ReadonlyArray<readonly [number, number]>): readonly [number, number] => {
  const projected = Py.sum(games.map(([, p]) => p))
  return [
    Py.sum(games.map(([scored, p]) => Math.abs(scored - p))) / games.length,
    projected ? Py.sum(games.map(([scored]) => scored)) / projected - 1 : 0,
  ]
}

const miss = (label: string, games: ReadonlyArray<Played.ProjectedGame>, playerId = ""): ProjectionMiss => {
  const [missed, lean] = missAndLean(games.map((g) => [g.scored, g.projected] as const))
  return { label, player_id: playerId, games: games.length, miss: missed, lean }
}

/** `source`'s misses over `games`, by position and by player; a game projected nothing counts for nothing. */
export const projectionErrors = (source: string, games: ReadonlyArray<Played.ProjectedGame>): ProjectionErrors => {
  const played = games.filter((g) => g.projected > 0)
  const positions = new Map<string, Array<Played.ProjectedGame>>()
  const players = new Map<string, Array<Played.ProjectedGame>>()
  for (const game of played) {
    positions.set(game.position, [...(positions.get(game.position) ?? []), game])
    players.set(game.player_id, [...(players.get(game.player_id) ?? []), game])
  }
  return {
    source,
    games: played.length,
    positions: Py.sorted(
      [...positions].filter(([position]) => position !== "").map(([position, found]) => miss(position, found)),
      (m) => m.miss,
      true,
    ),
    players: Py.sorted(
      [...players].map(([pid, found]) => miss(found[0]!.player, found, pid)),
      (m) => Math.abs(m.lean),
      true,
    ),
  }
}

// ── replays (`application/replays.py`) ─────────────────────────────────────

export const replayScope = (key: string, leagueId: string) => Stores.scope("hindcasts", key, leagueId)

/** `week`'s matchups, each simulated as it stood before kickoff beside its result; yours kept whole. */
export const replayWeek = (week: number, played: ReadonlyArray<Simulation.PlayedMatchup>, at: string): Played.ReplayedWeek => {
  const calls: Array<readonly [number, number]> = []
  let yours: KeptForecast | null = null
  for (const game of played) {
    const forecast = Forecasting.simulate(game.matchup, REPLAY_SIMULATIONS)
    const won = result(game.mine, game.theirs)
    calls.push([forecast.win, won])
    if (game.yours) {
      yours = {
        week,
        win: forecast.win,
        categories: forecast.categories,
        at,
        result: won,
        category_results: Object.fromEntries(Object.entries(game.categories).filter(([name]) => name in forecast.categories)),
        begun: false,
        replayed: true,
      }
    }
  }
  return { week, calls, yours }
}

// ── the engine ────────────────────────────────────────────────────────────

/** What a league's record is read from, each none where the competition keeps or reads no such thing. */
export interface Sources {
  readonly key: string
  readonly stores: Stores.Stores
  /** Whether the competition forecasts its weeks; with its matchup, whether this league has one to forecast. */
  readonly forecasts: Option.Option<{
    readonly matchup: (leagueId: string) => Effect.Effect<Option.Option<unknown>, Failure>
    readonly playedWeeks: (leagueId: string) => Effect.Effect<ReadonlyArray<number>, Failure>
    readonly playedMatchups: (leagueId: string, week: number) => Effect.Effect<ReadonlyArray<Simulation.PlayedMatchup>, Failure>
  }>
  /** A settled week as the league shows it, where its weeks can be opened. */
  readonly weekOf: Option.Option<(leagueId: string, week: number) => Effect.Effect<{ readonly result: WeekResult | null; readonly categories: ReadonlyArray<CategoryLine> }, Failure>>
  readonly projections: Option.Option<(leagueId: string) => Effect.Effect<readonly [string, ReadonlyArray<Played.ProjectedGame>], Failure>>
  /** A player's call on his price now, for grading one made a while ago. */
  readonly market: (leagueId: string, playerId: string) => Effect.Effect<MarketRead | null, Failure>
}

/** A keep this server may not make, logged: the Python app keeps the same. */
const kept = (what: string) => (effect: Effect.Effect<void, Failure>) =>
  effect.pipe(Effect.catch((error) => Effect.logWarning(`Not keeping ${what}: ${error.detail}`)))

export const accuracy = (sources: Sources, leagueId: string): Effect.Effect<Accuracy> =>
  Effect.gen(function* () {
    const { key, stores } = sources
    const now = yield* DateTime.now
    const at = Logs.wire(now)
    const forecastWhere = Logs.forecastScope(key, leagueId)

    // The kept forecasts, each week the league now shows settled given its result, and kept so.
    let settledWeeks: ReadonlyArray<KeptForecast> = []
    if (Option.isSome(sources.forecasts)) {
      const before = yield* stores.forecasts.forecasts(forecastWhere)
      settledWeeks = before
      if (Option.isSome(sources.weekOf)) {
        const weekOf = sources.weekOf.value
        settledWeeks = yield* Effect.forEach(before, (f) =>
          f.result !== null
            ? Effect.succeed(f)
            : weekOf(leagueId, f.week).pipe(
                Effect.map((week) => (week.result !== null ? settled(f, week.result, week.categories) : f)),
                Effect.catch((error) => Effect.as(Effect.logWarning(`Leaving week ${f.week}'s forecast unsettled: ${error.detail}`), f)),
              ),
        )
        if (JSON.stringify(settledWeeks) !== JSON.stringify(before)) yield* kept("the settled weeks")(stores.forecasts.save(forecastWhere, settledWeeks))
      }
    }

    // Every finished week the provider can rebuild, replayed once each and kept; none where it can rebuild none.
    const replays: ReadonlyArray<Played.ReplayedWeek> | null = yield* Option.match(sources.forecasts, {
      onNone: () => Effect.succeed(null),
      onSome: (port) =>
        Effect.gen(function* () {
          const weeks = yield* port.playedWeeks(leagueId)
          if (weeks.length === 0) return null
          const where = replayScope(key, leagueId)
          const before = new Map((yield* stores.replays.weeks(where)).map((w) => [w.week, w] as const))
          const fresh: Array<Played.ReplayedWeek> = []
          for (const week of weeks) {
            if (!before.has(week)) fresh.push(replayWeek(week, yield* port.playedMatchups(leagueId, week), at))
          }
          const every = Py.sorted([...before.values(), ...fresh], (w) => w.week)
          if (fresh.length > 0) yield* kept("the replayed weeks")(stores.replays.save(where, every))
          return every.filter((w) => weeks.includes(w.week))
        }).pipe(Effect.catch((error) => Effect.as(Effect.logWarning(`Showing no replay: ${error.detail}`), null))),
    })

    const history = weekHistory(settledWeeks, (replays ?? []).flatMap((w) => (w.yours === null ? [] : [w.yours])))
    const moves = yield* Logs.madeMoves(stores.moves, key, leagueId)

    // Every price called, each four weeks old given his figure now where it has none yet, and kept so.
    const marketWhere = Stores.scope("market", key, leagueId)
    const calls = yield* stores.markets.calls(marketWhere)
    const priced = yield* Effect.forEach(calls, (call) =>
      (call.later ?? null) !== null || DateTime.toEpochMillis(now) - instant(call.at) < MARKET_WAIT_DAYS * 86_400_000
        ? Effect.succeed(call)
        : sources.market(leagueId, call.player_id).pipe(
            Effect.map((read) => (read === null || read.measure !== call.measure ? call : { ...call, later: read.recent })),
            Effect.catch((error) => Effect.as(Effect.logWarning(`Leaving the call on ${call.player} ungraded: ${error.detail}`), call)),
          ),
    )
    if (JSON.stringify(priced) !== JSON.stringify(calls)) yield* kept("the graded calls")(stores.markets.save(marketWhere, priced))

    const graded = Py.sorted([...gradeStreamers(moves, history), ...gradeMarket(priced)], (c) => instant(c.at), true)
    const starts = [...settledWeeks.map((f) => f.at), ...moves.map((m) => m.suggested_at), ...priced.map((c) => c.at)]
    const since = Py.minBy(starts, instant) ?? null

    // The league's chances against its results; none where it has no tie to forecast and has kept none.
    let weeks: Calibration | null = null
    if (Option.isSome(sources.forecasts)) {
      const port = sources.forecasts.value
      const none =
        history.length === 0 &&
        (yield* port.matchup(leagueId).pipe(
          Effect.map(Option.isNone),
          Effect.catch((error) => Effect.as(Effect.logWarning(`Reading the league as forecast: ${error.detail}`), false)),
        ))
      weeks = none ? null : calibrateWeeks(history)
    }

    // Every league's settled weeks pooled, where this league's are too thin and the pool holds more.
    let pooledLeagues = 0
    let pooled: Calibration | null = null
    if (weeks !== null && weeks.matchups < THIN) {
      const found = yield* Effect.forEach(yield* stores.forecasts.scopes, (where) =>
        Effect.map(stores.forecasts.forecasts(where), (fs) => fs.filter((f) => f.result !== null)),
      )
      const all = found.flat()
      if (all.length > weeks.matchups) {
        pooledLeagues = found.filter((fs) => fs.length > 0).length
        pooled = calibrateWeeks(all)
      }
    }

    const projections = yield* Option.match(sources.projections, {
      onNone: () => Effect.succeed(null),
      onSome: (read) =>
        read(leagueId).pipe(
          Effect.map(([source, games]) => projectionErrors(source, games)),
          Effect.catch((error) => Effect.as(Effect.logWarning(`Showing no projection error: ${error.detail}`), null)),
        ),
    })

    return {
      since,
      weeks,
      pooled,
      pooled_leagues: pooledLeagues,
      categories: calibrateCategories(history),
      grades: grades(graded),
      calls: graded,
      projections,
      replayed: replays !== null && replays.length > 0 ? calibration(replays.flatMap((w) => w.calls)) : null,
      history: weeks !== null ? [...history].reverse() : [],
    }
  })
