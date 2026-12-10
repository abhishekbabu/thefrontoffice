/**
 * The week played many times over: win probability, and what each move does
 * to it (`application/forecasting.py`). Generic on purpose: a provider
 * describes its matchup, this plays it out, sums each side and counts the wins.
 *
 * Every die is rolled through `PyRandom` in the order Python rolls it, from
 * the same seeds (an int a week, a string a group or a ranged player), so a
 * seeded chance is the one the Python app gives. The week won on categories
 * (`categories`) is basketball's, and is ported with it.
 */
import { type Action, Fingerprint, Make, type MarginRange, Py, type ScoreRange, Simulation } from "@fo/domain"
import { PyRandom } from "./PyRandom"
import { quantile, result } from "./Results"

type Forecast = Simulation.Forecast
type LineupMove = Simulation.LineupMove
type MatchupInput = Simulation.MatchupInput
type Outcomes = Simulation.Outcomes

/** Enough that a win chance moves by well under a point between seeds. */
export const SIMULATIONS = 10_000

/** A move the to-do list lacks earns its own row once it adds a point of win chance. */
export const WORTH_A_ROW = 0.01

/** What a move must cost the chance of winning before it is no recommendation: a point. */
export const LOSING = -0.01

/** Weeks a free agent is ranged over. */
export const WIRE_DRAWS = 2_000

/** Play the matchup `simulations` times, with and without each move. */
export const simulate = (matchup: MatchupInput, simulations = SIMULATIONS): Forecast => {
  const rng = new PyRandom(matchup.seed)
  const everyone = [...matchup.mine, ...matchup.theirs, ...matchup.moves.flatMap((m) => m.into)]
  const shared = sharedFactors(everyone, matchup.seed, simulations)
  const draws = new Map<string, ReadonlyArray<number>>()
  // Both lineups first, then the movers: adding a move never changes anybody else's dice.
  for (const o of everyone) {
    if (!draws.has(o.player_id)) draws.set(o.player_id, draw(o, rng, simulations, shared.get(o.group)))
  }
  const mine = totals(matchup.mine, draws, simulations)
  const theirs = totals(matchup.theirs, draws, simulations)
  const margins = mine.map((m, i) => m - theirs[i]!)
  const win = winRate(margins)
  const moves = new Map(matchup.moves.map((move) => [move.key, winRate(withMove(move, mine, theirs, draws))] as const))
  // Undoing a move the lineup already makes is never the one to suggest.
  const open = matchup.moves.filter((move) => !move.made).map((move) => move.key)
  const best = Py.maxBy(open, (key) => moves.get(key)!) ?? ""
  const ranges: Record<string, ScoreRange> = {}
  for (const o of everyone) {
    if (o.samples.length > 0 && o.games > 0) ranges[o.player_id] = spread(draws.get(o.player_id)!, o.games)
  }
  return {
    win,
    margin: marginRange(margins),
    simulations,
    moves: Object.fromEntries(moves),
    best_move: best !== "" && moves.get(best)! > win ? best : "",
    categories: {},
    provisional: false,
    ranges,
  }
}

/** A player's simulated weeks as his floor, median and ceiling: their 10th, 50th and 90th percentile. */
export const spread = (draws: ReadonlyArray<number>, games = 1, unit = ""): ScoreRange => {
  const ordered = [...draws].sort((a, b) => a - b)
  return {
    floor: Py.round(quantile(ordered, 0.1), 1),
    median: Py.round(quantile(ordered, 0.5), 1),
    ceiling: Py.round(quantile(ordered, 0.9), 1),
    games,
    unit,
  }
}

/** One factor per group per simulated week, each group on dice of its own seeded by its name. */
const sharedFactors = (everyone: ReadonlyArray<Outcomes>, seed: number, simulations: number) => {
  const errors = new Map<string, number>()
  for (const o of everyone) if (o.group !== "" && o.shared_error !== 0) errors.set(o.group, o.shared_error)
  const factors = new Map<string, ReadonlyArray<number>>()
  for (const [group, error] of errors) {
    const rng = new PyRandom(`${seed}:${group}`)
    factors.set(group, Array.from({ length: simulations }, () => Math.max(0, rng.gauss(1, error))))
  }
  return factors
}

/** His score in each simulated week: what is on the board, plus the rest of a game if he plays. */
export const draw = (o: Outcomes, rng: PyRandom, simulations: number, shared?: ReadonlyArray<number>): Array<number> => {
  if (o.games !== 1) return drawGames(o, rng, simulations)
  const common = o.group !== "" ? Math.min(o.shared_error, o.projection_error) : 0
  // His own part of the projection's error, with the shared part taken out: `** 0.5`, as Python writes it.
  const error = (o.projection_error ** 2 - common ** 2) ** 0.5
  const draws: Array<number> = []
  for (let i = 0; i < simulations; i++) {
    const played = rng.random() < o.plays
    let game = o.samples.length > 0 ? rng.choice(o.samples) : 0
    if (error !== 0) game *= Math.max(0, rng.gauss(1, error))
    if (common !== 0) game *= shared !== undefined ? shared[i]! : Math.max(0, rng.gauss(1, common))
    draws.push(o.floor + (played ? o.remaining * game : 0))
  }
  return draws
}

/** His week where it is several games, or none: each drawn on its own, then summed a week at a time. */
const drawGames = (o: Outcomes, rng: PyRandom, simulations: number): Array<number> => {
  const games = o.games
  if (games <= 0 || o.samples.length === 0) return Array.from({ length: simulations }, () => o.floor)
  const flat = rng.choices(o.samples, { k: simulations * games })
  let weeks: Array<number> = []
  for (let i = 0; i < flat.length; i += games) weeks.push(Py.sum(flat.slice(i, i + games)))
  if (o.projection_error !== 0) weeks = weeks.map((week) => week * Math.max(0, rng.gauss(1, o.projection_error)))
  if (o.plays < 1) weeks = weeks.map((week) => (rng.random() < o.plays ? week : 0))
  return weeks.map((week) => o.floor + week)
}

const totals = (lineup: ReadonlyArray<Outcomes>, draws: ReadonlyMap<string, ReadonlyArray<number>>, simulations: number) => {
  const found = new Array<number>(simulations).fill(0)
  for (const o of lineup) {
    const points = draws.get(o.player_id)!
    for (let i = 0; i < simulations; i++) found[i]! += points[i]!
  }
  return found
}

/** The margins with `move` made: the same weeks, his draws swapped for theirs. */
const withMove = (
  move: LineupMove,
  mine: ReadonlyArray<number>,
  theirs: ReadonlyArray<number>,
  draws: ReadonlyMap<string, ReadonlyArray<number>>,
) => {
  let margins = mine.map((m, i) => m - theirs[i]!)
  for (const pid of move.out) {
    const found = draws.get(pid)
    if (found !== undefined) margins = margins.map((m, i) => m - found[i]!)
  }
  for (const o of move.into) {
    const found = draws.get(o.player_id)!
    margins = margins.map((m, i) => m + found[i]!)
  }
  return margins
}

const winRate = (margins: ReadonlyArray<number>): number => {
  if (margins.length === 0) return 0.5
  let won = 0
  for (const m of margins) won += result(m, 0)
  return won / margins.length
}

const marginRange = (margins: ReadonlyArray<number>): MarginRange => {
  const ordered = [...margins].sort((a, b) => a - b)
  const at = (share: number) => (ordered.length > 0 ? Py.round(quantile(ordered, share), 1) : 0)
  return { low: at(0.1), median: at(0.5), high: at(0.9) }
}

/** Each of `matchup.ranged`, his range over his games, each on dice of his own seeded by him. */
export const ranged = (matchup: MatchupInput, draws = WIRE_DRAWS): Record<string, ScoreRange> => {
  const found: Record<string, ScoreRange> = {}
  for (const o of matchup.ranged) {
    if (o.games > 0 && o.samples.length > 0) {
      found[o.player_id] = spread(draw(o, new PyRandom(`${matchup.seed}:${o.player_id}`), draws), o.games)
    }
  }
  return found
}

// ── the to-do list, by the chance of winning ──────────────────────────────

/** `f"{x:+.1%}"`: a signed share as a percentage to a tenth. */
export const signedPercent = (x: number): string => {
  const text = Py.percent(x, 1)
  return text.startsWith("-") ? text : `+${text}`
}

/** What a single move does, as a to-do item names it: who comes in, who goes out; a made one read forward. */
const identity = (move: LineupMove): string => {
  const into = move.into[0]?.player_id ?? ""
  const out = move.out[0] ?? ""
  return move.made ? `${out}\u0000${into}` : `${into}\u0000${out}`
}

/** What a move does to the chance of winning: made already, what undoing it would cost. */
const change = (move: LineupMove, forecast: Forecast): number => {
  const withIt = forecast.moves[move.key]!
  return move.made ? forecast.win - withIt : withIt - forecast.win
}

/** Each action with what it does to the chance of winning, where the simulation played it; in the order given. */
export const priced = (actions: ReadonlyArray<Action>, forecast: Forecast, matchup: MatchupInput): Array<Action> => {
  const byMove = new Map(matchup.moves.map((m) => [identity(m), m] as const))
  return actions.map((action) => {
    const move = byMove.get(`${action.player_id}\u0000${action.replaces}`)
    return move !== undefined && move.key in forecast.moves ? { ...action, win_change: change(move, forecast) } : action
  })
}

/** Whether the simulation prices `action` at a loss or worse. */
export const losing = (action: Action): boolean => action.win_change !== null && action.win_change <= LOSING

/** `action`, unless priced at a loss: then a keeper's add that would start him becomes a depth add, anything else dropped. */
const held = (action: Action, names: ReadonlyMap<string, string>): Action | undefined => {
  const cost = action.win_change
  if (cost === null || cost > LOSING) return action
  const pick = names.get(action.player_id)
  const starter = names.get(action.replaces)
  if (action.kind !== "waiver" || action.pickup !== "keeper" || !pick || !starter) return undefined
  const keeper = action.reason.split(". ")[0]!.replace(/\.+$/, "")
  return Fingerprint.stamped({
    ...action,
    key: `${action.key || action.title}:depth`,
    title: `Add ${pick}, keep starting ${starter}`,
    reason: `${keeper}. Depth, not a start: starting him over ${starter} prices at ${signedPercent(cost)} to win.`,
    urgency: "later",
    replaces: "",
    win_change: null,
    players: action.players.filter((p) => p.player_id !== action.replaces),
  })
}

const oddsRow = (move: LineupMove, forecast: Forecast): Action => {
  const gain = forecast.moves[move.key]! - forecast.win
  return Make.action({
    kind: "lineup",
    urgency: "soon",
    key: `odds:${move.key}`,
    title: move.title,
    reason: `Best single move for win odds: +${Py.percent(gain, 1)}. Projections alone wouldn't make it; his range fits this matchup.`,
    player_id: move.into[0]?.player_id ?? "",
    replaces: move.out[0] ?? "",
    win_change: gain,
  })
}

/** A start/sit with both players' ranges, and the odds' stance where they turned it. */
const rangedAction = (action: Action, forecast: Forecast, names: ReadonlyMap<string, string>): Action => {
  const start = forecast.ranges[action.player_id]
  const sit = forecast.ranges[action.replaces]
  if (start === undefined || sit === undefined || action.ranges !== null) return action
  const gains = action.win_change !== null && action.win_change > 0
  const lean = gains ? Simulation.turned(start, sit, forecast.win) : null
  const call = { start, sit, stance: lean, category: "" }
  if (lean === null) return { ...action, ranges: call }
  const who = names.get(action.player_id) || "him"
  const reason = `${lean === "chase" ? "Behind" : "Ahead"}: start ${who} for the higher ${lean === "chase" ? "ceiling" : "floor"}`
  return Fingerprint.stamped({ ...action, ranges: call, reason })
}

/** The to-do list with what each move does to the chance of winning, ordered by it within each urgency. */
export const ranked = (actions: ReadonlyArray<Action> | null, forecast: Forecast, matchup: MatchupInput): Array<Action> | null => {
  if (actions === null) return null
  const names = new Map([...matchup.mine, ...matchup.moves.flatMap((m) => m.into)].map((o) => [o.player_id, o.name] as const))
  const pricedActions = priced(actions, forecast, matchup)
  const listed = new Set(pricedActions.map((a) => `${a.player_id}\u0000${a.replaces}`))
  let found = pricedActions.flatMap((action) => held(action, names) ?? [])
  const best = matchup.moves.find((m) => m.key === forecast.best_move)
  if (best !== undefined && forecast.moves[best.key]! - forecast.win >= WORTH_A_ROW && !listed.has(identity(best))) {
    found.push(oddsRow(best, forecast))
  }
  found = found.map((action) => rangedAction(action, forecast, names))
  return Py.sorted(found, (a) => [Simulation.urgencyRank(a.urgency), -(a.win_change ?? -Infinity)])
}

/** Each player brought in by a move, at the move that does the most for the chance of winning. */
export const pickupChances = (forecast: Forecast, matchup: MatchupInput): Array<Simulation.PickupChance> => {
  const best = new Map<string, readonly [number, string]>()
  for (const move of matchup.moves) {
    if (move.made || move.into.length === 0 || !(move.key in forecast.moves)) continue
    const playerId = move.into[0]!.player_id
    const gain = forecast.moves[move.key]! - forecast.win
    const before = best.get(playerId)
    if (before === undefined || gain > before[0]) best.set(playerId, [gain, move.title])
  }
  return [...best].map(([player_id, [win_change, title]]) => ({ player_id, win_change, title, range: forecast.ranges[player_id] ?? null }))
}

// ── kept across requests ──────────────────────────────────────────────────

/** Matchups whose forecast is kept: the same inputs and seed always give the same answer. */
export const REMEMBERED = 16

const kept = new Map<string, Forecast>()

/** `simulate`, kept by the matchup it was given (`remembered`). */
export const remembered = (matchup: MatchupInput): Forecast => {
  const key = JSON.stringify(matchup)
  const found = kept.get(key)
  if (found !== undefined) {
    kept.delete(key)
    kept.set(key, found)
    return found
  }
  const forecast = simulate(matchup)
  kept.set(key, forecast)
  if (kept.size > REMEMBERED) kept.delete(kept.keys().next().value!)
  return forecast
}

/** This week's forecast of `matchup`, marked provisional where its schedule is not final: `ForecastEngine.forecast`. */
export const forecastOf = (matchup: MatchupInput): Forecast => {
  const forecast = remembered(matchup)
  return matchup.provisional ? { ...forecast, provisional: true } : forecast
}
