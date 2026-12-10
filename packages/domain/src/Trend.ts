import type { RoleDependence } from "./models/Roles"
import type { Holder, Opportunity, StartSource, UsageTrend } from "./models/Trends"
import * as Py from "./Py"

/**
 * Which way a player's shares of the game moved, and what a breakout is: the
 * one rule every competition's trends are read by (`domain/models/trends.py`).
 */

/** The least a share must move, as a part of his season figure, to count as moving. */
export const RISE = 0.15
/** Shares that must rise together, none falling, for a breakout. */
export const BREAKOUT_MEASURES = 2
/** Fewest recent games a breakout rests on. */
export const BREAKOUT_GAMES = 2
/** How far his playing time may slip against his season and his role still count as growing. */
export const GATE_SLACK = 0.05
/** Fewest earlier games a new starter must have come off the bench in. */
export const STARTER_BEFORE = 2
/** The most one share's change counts toward a lift, as a multiple of his season figure. */
export const LIFT_CAP = 2

/**
 * A share and which way it moved: up or down where the move is at least
 * `step` and at least `RISE` of his season figure, a rise only where it
 * reaches `least`; flat otherwise.
 */
export const opportunity = (
  label: string,
  recent: number,
  season: number,
  options: { readonly step: number; readonly least?: number; readonly run?: ReadonlyArray<number>; readonly percent?: boolean },
): Opportunity => {
  const change = recent - season
  const moved =
    Math.abs(change) >= options.step && Math.abs(change) >= RISE * Math.abs(season) && (change < 0 || recent >= (options.least ?? 0))
  return {
    label,
    recent,
    season,
    way: !moved ? "flat" : change > 0 ? "up" : "down",
    percent: options.percent ?? false,
    run: [...(options.run ?? [])],
  }
}

/** Whether his playing time, the first share, held against his season. None to read is no gate. */
export const gated = (measures: ReadonlyArray<Opportunity>): boolean => {
  const time = measures[0]
  return time === undefined || time.recent >= time.season * (1 - GATE_SLACK)
}

/** A role growing: a share up, none down, and his playing time held. */
export const rising = (measures: ReadonlyArray<Opportunity>): boolean =>
  gated(measures) && measures.some((m) => m.way === "up") && !measures.some((m) => m.way === "down")

/** A role breaking out: rising, with at least `BREAKOUT_MEASURES` shares up, over at least `BREAKOUT_GAMES`. */
export const breakout = (measures: ReadonlyArray<Opportunity>, games: number): boolean =>
  games >= BREAKOUT_GAMES && rising(measures) && measures.filter((m) => m.way === "up").length >= BREAKOUT_MEASURES

/** Whether he started each of his last `recent` games having started under half the ones before. */
export const newStarter = (starts: ReadonlyArray<boolean>, recent: number): boolean => {
  const before = recent ? starts.slice(0, Math.max(0, starts.length - recent)) : starts
  const last = recent ? starts.slice(-recent) : []
  return (
    last.length > 0 &&
    last.length === recent &&
    last.every(Boolean) &&
    before.length >= STARTER_BEFORE &&
    before.filter(Boolean).length < before.length / 2
  )
}

/** How far his shares moved together: the mean of each one's change against his season, each capped. */
export const lift = (measures: ReadonlyArray<Opportunity>): number => {
  if (measures.length === 0) return 0
  const change = (m: Opportunity) => {
    if (!m.season) return m.recent ? LIFT_CAP : 0
    return Math.max(-LIFT_CAP, Math.min(LIFT_CAP, (m.recent - m.season) / m.season))
  }
  return Py.sum(measures.map(change)) / measures.length
}

/** A player's trend with its breakout and lift read off its measures, by this module's one rule. */
export const trend = (fields: {
  readonly player_id: string
  readonly name: string
  readonly held: Holder
  readonly games: number
  readonly measures: ReadonlyArray<Opportunity>
  readonly position?: string
  readonly team?: string
  readonly status?: string
  readonly reason?: RoleDependence | null
  readonly starts?: ReadonlyArray<boolean>
  readonly start_source?: StartSource
}): UsageTrend => {
  const starts = fields.starts ?? []
  return {
    player_id: fields.player_id,
    name: fields.name,
    position: fields.position ?? "",
    team: fields.team ?? "",
    status: fields.status ?? "",
    held: fields.held,
    games: fields.games,
    measures: [...fields.measures],
    rising: rising(fields.measures),
    breakout: breakout(fields.measures, fields.games),
    lift: lift(fields.measures),
    reason: fields.reason ?? null,
    new_starter: newStarter(starts, fields.games),
    start_source: starts.length > 0 ? (fields.start_source ?? "reported") : null,
  }
}
