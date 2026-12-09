import { Py } from "@fo/domain"
import { Fpl, type FplFailure, FplClient } from "@fo/platforms"
import { Effect } from "effect"
import * as Shared from "../shared/Worth"
import { AVERAGE_DIFFICULTY, NO_STRENGTH, type Strength, cleanSheet, strength } from "./CleanSheets"
import { APPEARANCE_POINTS, ASSIST_POINTS, CLEAN_SHEET_POINTS, GOAL_POINTS, plays, SAVES_PER_POINT } from "./Rules"

/**
 * What an FPL player is worth: the one figure the eleven, the armband,
 * transfers and the market are weighed on (`premier_league/worth.py`).
 *
 *     match   = (1 − UNDERLYING_WEIGHT) × blend(form × difficulty, outlook) + UNDERLYING_WEIGHT × underlying
 *     week    = Σ match over the club's fixtures × availability × usage
 *     horizon = Σ week over the next `HORIZON` gameweeks, availability recovering week by week
 *
 * Every figure is computed in Python's order of operations, its sums
 * compensated as CPython's are, so both servers reach the same bits.
 */

/** Finished gameweeks his form is read over. */
export const FORM_WEEKS = 5
/** Gameweeks a transfer is weighed over: this one and the three after. */
export const HORIZON = 4
/** How far each step of FPL's 1-5 fixture difficulty moves a match. */
export const DIFFICULTY_STEP = 0.1
/** The share of a match that his underlying numbers decide. */
export const UNDERLYING_WEIGHT = 0.25
/** Matches of his season average his recent form is settled with. */
export const SETTLE_MATCHES = 5
/** How far `ep_next` must sit from `form` to count as a projection of its own. */
export const PROJECTION_TOLERANCE = 0.05
/** The fewest minutes a per-90 rate is divided by: three full matches. */
export const RATE_MINUTES = 270
export const USAGE_STEADY = 60
export const USAGE_SWING = 45
export const USAGE_GAMES = 3
/** How much of a doubt is left a gameweek later. */
export const RECOVERY = 0.5
/** Unavailable or not in the squad: usually a player sold or loaned out. */
export const GONE: ReadonlySet<string> = new Set(["u", "n"])

/** One player's worth, and the parts it is made of. */
export interface Worth {
  /** What he adds the gameweek being decided. */
  readonly week: number
  /** What he adds over the next `HORIZON` gameweeks. */
  readonly horizon: number
  readonly form: number | null
  /** FPL's own projection for the gameweek (`ep_next`). */
  readonly outlook: number
  readonly projected: boolean
  readonly underlying: number | null
  /** His club's matches in the gameweek being decided. */
  readonly fixtures: ReadonlyArray<Fpl.Opponent>
  readonly availability: number
  readonly usage: number
  readonly weeks: ReadonlyArray<number>
}

/** What a match of him is worth when he plays it; null with no match or no chance. */
export const perMatch = (worth: Worth): number | null =>
  worth.fixtures.length === 0 || !worth.availability ? null : worth.week / (worth.fixtures.length * worth.availability)

/**
 * Every player's `Worth`, read the way the rules ask for a value: a function
 * of a player. Keeps the fixtures it was figured on, by gameweek from the one
 * decided.
 */
export interface Valuation {
  /** His worth the gameweek being decided, nought where he has none. */
  (player: Fpl.Player): number
  readonly of: (player: Fpl.Player) => Worth | undefined
  readonly horizon: (player: Fpl.Player) => number
  readonly weeks: ReadonlyMap<number, ReadonlyArray<Fpl.Fixture>>
}

export const makeValuation = (
  worths: ReadonlyMap<number, Worth>,
  weeks: ReadonlyMap<number, ReadonlyArray<Fpl.Fixture>> = new Map(),
): Valuation => Object.assign((player: Fpl.Player) => worths.get(player.id)?.week ?? 0, {
  of: (player: Fpl.Player) => worths.get(player.id),
  horizon: (player: Fpl.Player) => worths.get(player.id)?.horizon ?? 0,
  weeks,
})

/** What one player did over the window. */
export interface Record {
  readonly points: number
  readonly matches: number
  readonly minutes: number
  readonly bonus: number
  readonly defending: number
  /** His minutes a match in each gameweek his club played, oldest first. */
  readonly perMatch: ReadonlyArray<number>
}

/** His points, matches and minutes over the window, summed. */
export const record = (pid: number, weeks: Iterable<ReadonlyMap<number, Fpl.LiveStat>>): Record => {
  const lines = [...weeks].flatMap((week) => {
    const line = week.get(pid)
    return line === undefined ? [] : [line]
  })
  const add = (field: (line: Fpl.LiveStat) => number) => lines.reduce((total, line) => total + field(line), 0)
  return {
    points: add((line) => line.points),
    matches: add((line) => line.matches),
    minutes: add((line) => line.minutes),
    bonus: add((line) => line.bonus),
    defending: add((line) => line.defending),
    perMatch: lines.filter((line) => line.matches).map((line) => line.minutes / line.matches),
  }
}

/** Whether FPL's `ep_next` says anything `form` does not. */
export const projected = (player: Fpl.Player): boolean => Math.abs(player.expectedPoints - player.form) > PROJECTION_TOLERANCE

/** His points per match over the window, settled toward his season's; null with neither. */
export const settled = (player: Fpl.Player, run: Record, played: number): number | null => {
  const season = played ? player.totalPoints / played : null
  if (!run.matches) return season
  if (season === null) return run.points / run.matches
  return (run.points + SETTLE_MATCHES * season) / (run.matches + SETTLE_MATCHES)
}

/** What a fixture's 1-5 difficulty multiplies a match by; an unrated one counts as average. */
export const difficulty = (rating: number): number => 1 + DIFFICULTY_STEP * (AVERAGE_DIFFICULTY - (rating || AVERAGE_DIFFICULTY))

/** His chance of playing the next gameweek, from nought to one. */
export const availability = (player: Fpl.Player): number => {
  if (!plays(player)) return 0
  return player.chanceOfPlaying === null ? 1 : player.chanceOfPlaying / 100
}

/** His chance `ahead` gameweeks past the next; nought throughout for a player gone. */
export const recovered = (player: Fpl.Player, chance: number, ahead: number): number =>
  GONE.has(player.status) ? 0 : 1 - (1 - chance) * RECOVERY ** ahead

/** The share of his club's minutes he played: over the window, else the season, else unknown. */
const share = (player: Fpl.Player, run: Record, played: number): number | null => {
  if (run.matches) return Math.min(1, run.minutes / (90 * run.matches))
  if (played && player.minutes) return Math.min(1, player.minutes / (90 * played))
  return null
}

const per90 = (total: number, minutes: number) => (total * 90) / Math.max(minutes, RATE_MINUTES)

/** What a match of him should score against `opponent`, from his underlying numbers; null without minutes. */
export const underlying = (
  player: Fpl.Player,
  run: Record,
  part: number | null,
  opponent: Fpl.Opponent,
  clubs: Strength,
): number | null => {
  if (part === null) return null
  const minutes = player.minutes
  const attacking =
    (per90(player.expectedGoals, minutes) * (GOAL_POINTS[player.position] ?? 0) + per90(player.expectedAssists, minutes) * ASSIST_POINTS) *
    difficulty(opponent.difficulty)
  const clean = cleanSheet(clubs, player.team, opponent) * (CLEAN_SHEET_POINTS[player.position] ?? 0)
  const saves = per90(player.saves, minutes) / SAVES_PER_POINT
  const bonus = per90(player.bonus, minutes)
  const defending = run.matches ? run.defending / run.matches : 0
  return part * (APPEARANCE_POINTS + attacking + clean + saves + bonus) + defending
}

/** One player's `Worth` from his run and his club's fixtures, gameweek by gameweek from the one decided. */
export const value = (
  player: Fpl.Player,
  run: Record,
  schedule: ReadonlyArray<ReadonlyMap<string, ReadonlyArray<Fpl.Opponent>>>,
  played: number,
  clubs: Strength,
): Worth => {
  const first = schedule[0]?.get(player.team) ?? []
  const projects = projected(player)
  const form = settled(player, run, played)
  const part = share(player, run, played)
  const nudge = Shared.usage(run.perMatch, { steadyFrom: USAGE_STEADY, swingsBy: USAGE_SWING, fewest: USAGE_GAMES })
  const chance = availability(player)

  const match = (opponent: Fpl.Opponent): number => {
    const scale = difficulty(opponent.difficulty)
    const expected = underlying(player, run, part, opponent, clubs)
    const projection = (player.expectedPoints / Math.max(first.length, 1)) * scale
    // Before a minute has been played the projection is all there is, form or not.
    const outlook = projects || expected === null ? projection : expected
    const blended = Shared.blend(form === null ? null : form * scale, outlook) || 0
    return expected === null ? blended : (1 - UNDERLYING_WEIGHT) * blended + UNDERLYING_WEIGHT * expected
  }

  const weeks = schedule.map(
    (byClub, ahead) => Py.sum((byClub.get(player.team) ?? []).map(match)) * recovered(player, chance, ahead) * nudge,
  )
  const opener = first[0]
  return {
    week: weeks.length > 0 ? Py.round(weeks[0] ?? 0, 2) : 0,
    horizon: Py.round(Py.sum(weeks), 2),
    form,
    outlook: player.expectedPoints,
    projected: projects,
    underlying: opener === undefined ? null : underlying(player, run, part, opener, clubs),
    fixtures: first,
    availability: chance,
    usage: nudge,
    weeks: weeks.map((week) => Py.round(week, 2)),
  }
}

/** Each club's matches in one gameweek, both sides of every fixture. */
const byClub = (fixtures: ReadonlyArray<Fpl.Fixture>): ReadonlyMap<string, ReadonlyArray<Fpl.Opponent>> => {
  const clubs = new Map<string, Array<Fpl.Opponent>>()
  for (const fixture of fixtures) {
    for (const club of [fixture.home, fixture.away]) {
      const opponent = Fpl.opponentOf(fixture, club)
      if (opponent === null) continue
      const found = clubs.get(club) ?? []
      found.push(opponent)
      clubs.set(club, found)
    }
  }
  return clubs
}

/**
 * Every player's `Worth` from the window's `results`, oldest first, and each
 * gameweek's `fixtures`, the first the one decided. `played` is how many
 * gameweeks of the season are over.
 */
export const valuation = (
  catalog: ReadonlyMap<number, Fpl.Player>,
  results: ReadonlyMap<number, ReadonlyMap<number, Fpl.LiveStat>>,
  fixtures: ReadonlyMap<number, ReadonlyArray<Fpl.Fixture>>,
  played: number,
  clubs: Strength = NO_STRENGTH,
): Valuation => {
  const schedule = [...fixtures.values()].map(byClub)
  const worths = new Map<number, Worth>()
  for (const [pid, player] of catalog) worths.set(pid, value(player, record(pid, results.values()), schedule, played, clubs))
  return makeValuation(worths, fixtures)
}

/** FPL's failure, logged and carried on from with `fallback`: an enrichment, never the page. */
const without = <A>(what: string, fallback: A) => (error: FplFailure) =>
  Effect.as(Effect.logWarning(`${what}: ${error.detail}`), fallback)

/**
 * Every player's worth for `upcoming` and the `HORIZON` from it. Form
 * degrades to the projection alone where the results will not load, and
 * clean-sheet odds to the fixtures' difficulty; the gameweek's fixtures do
 * not degrade, since without them a blank cannot be told from a match.
 */
export const gather = Effect.fn("PremierLeague.worth")(function* (upcoming: Fpl.Gameweek) {
  const client = yield* FplClient
  const gameweeks = yield* client.gameweeks
  const finished = gameweeks.filter((g) => g.finished && g.id < upcoming.id).map((g) => g.id)
  const window = finished.slice(-FORM_WEEKS)
  const results =
    window.length > 0
      ? yield* client.results(window).pipe(
          Effect.catch(without("Valuing on projections alone, without recent form", new Map<number, ReadonlyMap<number, Fpl.LiveStat>>())),
        )
      : new Map<number, ReadonlyMap<number, Fpl.LiveStat>>()
  const found = gameweeks.filter((g) => upcoming.id <= g.id && g.id < upcoming.id + HORIZON).map((g) => g.id)
  const weeks = found.length > 0 ? found : [upcoming.id]
  const fixtures = new Map<number, ReadonlyArray<Fpl.Fixture>>()
  for (const week of weeks) fixtures.set(week, yield* client.fixtures(week))
  const catalog = yield* client.players
  const clubs = yield* client.seasonFixtures.pipe(
    Effect.map((season) => strength(catalog, season)),
    Effect.catch(without("Reading clean sheets by fixture difficulty, without the season's matches", NO_STRENGTH)),
  )
  return valuation(catalog, results, fixtures, finished.length, clubs)
})
