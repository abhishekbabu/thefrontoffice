import { Py } from "@fo/domain"
import { Fpl } from "@fo/platforms"

/**
 * The chance a club keeps a clean sheet in one match: its defence against the
 * attack it faces, home or away (`premier_league/clean_sheets.py`).
 *
 *     goals against = league average × opponent's attack × his club's defence × the opponent's venue
 *     clean sheet   = exp(−goals against)
 *
 * Each rate is settled toward the league's average by `PRIOR_MATCHES` of it;
 * a club with no season to read stands on the fixture's difficulty.
 */

/** Matches of the league average a club's own rate is settled with. */
export const PRIOR_MATCHES = 6

/** Matches of an even split the league's home advantage is settled with. */
export const VENUE_PRIOR_MATCHES = 40

/** The chance of a clean sheet by the fixture's difficulty, for a club with no season to read. */
export const DIFFICULTY_ODDS: Readonly<Record<number, number>> = { 1: 0.5, 2: 0.4, 3: 0.3, 4: 0.2, 5: 0.12 }

export const AVERAGE_DIFFICULTY = 3

/** Every club's attack and defence beside the league's, and what playing at home is worth. */
export interface Strength {
  /** Goals a side scores in a match across the league; nought with none. */
  readonly average: number
  readonly attack: ReadonlyMap<string, number>
  readonly defence: ReadonlyMap<string, number>
  /** What a home side's goals are multiplied by; an away side's by 2 − this. */
  readonly home: number
}

export const NO_STRENGTH: Strength = { average: 0, attack: new Map(), defence: new Map(), home: 1 }

/** The goals `club` should concede against `opponent`; null where either has played nothing. */
export const conceded = (strength: Strength, club: string, opponent: Fpl.Opponent): number | null => {
  const defence = strength.defence.get(club)
  const attack = strength.attack.get(opponent.club)
  if (defence === undefined || attack === undefined) return null
  // `opponent.home` says whether `club` is at home, so the attack it faces is the other way round.
  const venue = opponent.home ? 2 - strength.home : strength.home
  return strength.average * attack * defence * venue
}

/** The chance `club` keeps a clean sheet against `opponent`: Poisson on `conceded`, else by difficulty. */
export const cleanSheet = (strength: Strength, club: string, opponent: Fpl.Opponent): number => {
  const expected = conceded(strength, club, opponent)
  if (expected === null) {
    return DIFFICULTY_ODDS[opponent.difficulty || AVERAGE_DIFFICULTY] ?? DIFFICULTY_ODDS[AVERAGE_DIFFICULTY] ?? 0
  }
  return Math.exp(-expected)
}

/** Each club's expected goals for, its players' summed, and against, its keepers' summed, in catalog order. */
const expected = (catalog: Iterable<Fpl.Player>) => {
  const scored = new Map<string, number>()
  const against = new Map<string, number>()
  for (const player of catalog) {
    scored.set(player.team, (scored.get(player.team) ?? 0) + player.expectedGoals)
    if (player.position === "GKP") against.set(player.team, (against.get(player.team) ?? 0) + player.expectedGoalsConceded)
  }
  return [scored, against] as const
}

/** Each club's real goals for and against, where the catalog carries no expected ones. */
const goals = (played: ReadonlyArray<Fpl.Fixture>) => {
  const scored = new Map<string, number>()
  const against = new Map<string, number>()
  const add = (into: Map<string, number>, club: string, n: number) => into.set(club, (into.get(club) ?? 0) + n)
  for (const f of played) {
    add(scored, f.home, f.homeScore)
    add(scored, f.away, f.awayScore)
    add(against, f.home, f.awayScore)
    add(against, f.away, f.homeScore)
  }
  return [scored, against] as const
}

/** `sum(totals.values())`, compensated as CPython sums floats. */
const sumOf = (totals: ReadonlyMap<string, number>) => Py.sum(totals.values())

/** Every club's `Strength` from the season so far: the matches kicked off, and the catalog's expected goals. */
export const strength = (catalog: ReadonlyMap<number, Fpl.Player>, fixtures: ReadonlyArray<Fpl.Fixture>): Strength => {
  const played = fixtures.filter((f) => f.started || f.finished)
  if (played.length === 0) return NO_STRENGTH
  const matches = new Map<string, number>()
  for (const f of played) for (const club of [f.home, f.away]) matches.set(club, (matches.get(club) ?? 0) + 1)
  const homeGoals = played.reduce((sum, f) => sum + f.homeScore, 0)
  const awayGoals = played.reduce((sum, f) => sum + f.awayScore, 0)
  let [scored, against] = expected(catalog.values())
  if (!sumOf(scored)) [scored, against] = goals(played)
  const average = sumOf(scored) / (2 * played.length)
  if (average <= 0) return NO_STRENGTH
  const rate = (totals: ReadonlyMap<string, number>, club: string) =>
    ((totals.get(club) ?? 0) / average + PRIOR_MATCHES) / ((matches.get(club) ?? 0) + PRIOR_MATCHES)
  const split = homeGoals + awayGoals ? (2 * homeGoals) / (homeGoals + awayGoals) : 1
  return {
    average,
    attack: new Map([...matches.keys()].map((club) => [club, rate(scored, club)])),
    defence: new Map([...matches.keys()].map((club) => [club, rate(against, club)])),
    home: (played.length * split + VENUE_PRIOR_MATCHES) / (played.length + VENUE_PRIOR_MATCHES),
  }
}
