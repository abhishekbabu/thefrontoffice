import type { MarginRange } from "./models/Matchup"
import type { ScoreRange } from "./models/Ranges"

/**
 * What simulating one matchup takes and gives (`domain/models/matchup.py`):
 * lineups in, outcomes and ranges out. Never on the wire, so plain records
 * rather than Schemas; `Forecast` is kept by the forecast log, whose own
 * Schema reads it back.
 */

/** One player's week as a range of equally likely scores: what the simulation draws from. */
export interface Outcomes {
  readonly player_id: string
  readonly name: string
  readonly projection: number
  /** Equally likely full-game scores. Empty means he scores only `floor`. */
  readonly samples: ReadonlyArray<number>
  /** The chance he plays at all; otherwise he adds nothing past `floor`. */
  readonly plays: number
  /** Points already on the board. */
  readonly floor: number
  /** How much of a full game is still to come. */
  readonly remaining: number
  /** Spread of a factor around 1 scaling his whole game in each simulated week. */
  readonly projection_error: number
  /** Players whose weeks rise and fall together; empty for a player whose week is his own. */
  readonly group: string
  /** The part of `projection_error` everyone in `group` shares. */
  readonly shared_error: number
  /** How many games he has left in the week, each drawn from `samples` on its own. */
  readonly games: number
}

/** `Outcomes(player_id, name, projection, samples, ...)` with the dataclass's defaults. */
export const outcomes = (
  fields: Pick<Outcomes, "player_id" | "name" | "projection" | "samples"> & Partial<Outcomes>,
): Outcomes => ({
  plays: 1,
  floor: 0,
  remaining: 1,
  projection_error: 0,
  group: "",
  shared_error: 0,
  games: 1,
  ...fields,
})

/** One change to the manager's lineup the simulation should price. */
export interface LineupMove {
  readonly key: string
  readonly title: string
  /** Player ids the move takes out of the lineup. */
  readonly out: ReadonlyArray<string>
  /** Who comes in instead. */
  readonly into: ReadonlyArray<Outcomes>
  /** Already in `mine`: the move is written as its undo. */
  readonly made: boolean
}

/** Both lineups, the moves to price, and a seed so the answer holds still between reloads. */
export interface MatchupInput {
  readonly mine: ReadonlyArray<Outcomes>
  readonly theirs: ReadonlyArray<Outcomes>
  readonly moves: ReadonlyArray<LineupMove>
  readonly seed: number
  /** Players to range but not price. */
  readonly ranged: ReadonlyArray<Outcomes>
  /** Whether games are still to be added to the week, so any forecast of it runs short. */
  readonly provisional: boolean
}

export const matchupInput = (fields: Pick<MatchupInput, "mine" | "theirs"> & Partial<MatchupInput>): MatchupInput => ({
  moves: [],
  seed: 0,
  ranged: [],
  provisional: false,
  ...fields,
})

/** Whether any of the week has been played: a figure on the board, or a game under way or over. */
export const begun = (matchup: MatchupInput): boolean =>
  [...matchup.mine, ...matchup.theirs].some((o) => o.floor !== 0 || o.remaining < 1)

/** The week played many times over, and what each move does to it (a points week's fields). */
export interface Forecast {
  /** Chance of winning, a tie counting half. */
  readonly win: number
  readonly margin: MarginRange
  readonly simulations: number
  /** Each move's key, and the chance of winning with it. */
  readonly moves: Readonly<Record<string, number>>
  /** The move that most raises the chance, if any does; empty otherwise. */
  readonly best_move: string
  /** Each category's chance, in a week won on categories; empty otherwise. */
  readonly categories: Readonly<Record<string, number>>
  readonly provisional: boolean
  /** Each player's week as the simulation played it, by id. */
  readonly ranges: Readonly<Record<string, ScoreRange>>
}

/** A matchup already played, rebuilt as it stood before it began, with how it ended. */
export interface PlayedMatchup {
  readonly week: number
  readonly matchup: MatchupInput
  readonly mine: number
  readonly theirs: number
  /** Each category's result, 1 won, 0 lost, a half level, in a week won on categories. */
  readonly categories: Readonly<Record<string, number>>
  /** Whether it is your own matchup. */
  readonly yours: boolean
}

/** What one available player would do to this week's chance of winning. */
export interface PickupChance {
  readonly player_id: string
  readonly win_change: number
  readonly title: string
  readonly range: ScoreRange | null
}

// ── reading a start by both ranges (`domain/models/ranges.py`) ───────────────

/** How far from an even week the odds must be before a start leans to a ceiling or a floor. */
export const EVEN = 0.05

export type Stance = "chase" | "protect"

/** The end of a range `stance` values: the ceiling to chase, the floor to protect, else the median. */
export const end = (range: ScoreRange, stance: Stance | null): number =>
  stance === "chase" ? range.ceiling : stance === "protect" ? range.floor : range.median

/** What a chance of winning asks of a start: chase below an even week, protect above it, none near it. */
export const stance = (win: number): Stance | null => (win < 0.5 - EVEN ? "chase" : win > 0.5 + EVEN ? "protect" : null)

/** The better start of two for a week won with chance `win`; the first where they are level in both. */
export const preferred = (first: ScoreRange, second: ScoreRange, win: number): ScoreRange => {
  const lean = stance(win)
  if (end(first, lean) !== end(second, lean)) return end(first, lean) > end(second, lean) ? first : second
  return second.median > first.median ? second : first
}

/** The stance under which `start` is the better start although `sit` has the higher median; null otherwise. */
export const turned = (start: ScoreRange, sit: ScoreRange, win: number): Stance | null => {
  const lean = stance(win)
  if (lean === null || start.median >= sit.median) return null
  return preferred(start, sit, win) === start ? lean : null
}

/** Where an urgency sorts, most pressing first: `urgency_rank`. */
export const urgencyRank = (urgency: "now" | "soon" | "later"): number => ["now", "soon", "later"].indexOf(urgency)
