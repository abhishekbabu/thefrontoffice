import { Py, Simulation, Stats } from "@fo/domain"
import { Fpl } from "@fo/platforms"
import { fixturesByClub, plays, type Roster, substitutionChances } from "./Rules"

/**
 * A head-to-head gameweek as the simulation reads it (`premier_league/forecast.py`):
 * each side's eleven, its captain, and its bench. Each player's match is
 * drawn from his own recent matches, once for every match his club has left
 * in the gameweek; for a gameweek still to come they are scaled to his worth
 * a match. The captain counts twice by appearing twice: the same draw. A
 * bench player comes on with the exact chance the auto-sub rules bring him on.
 */

/** How far back a player's matches are read from. */
export const RECENT_GAMEWEEKS = 8

/** Spread of a factor on a player's whole gameweek, for how far his recent matches may be off the one to come. */
export const FORM_ERROR = 0.1

/** What a gameweek's draws turn on, for both sides alike. */
export interface Gameweek {
  /** Each club's matches this gameweek. */
  readonly fixtures: ReadonlyMap<string, ReadonlyArray<Fpl.Opponent>>
  /** Each player's matches this season, oldest first. */
  readonly games: ReadonlyMap<number, ReadonlyArray<Fpl.PlayerGame>>
  /** What each has scored so far, once the gameweek is under way. */
  readonly live: ReadonlyMap<number, Fpl.LiveStat>
  /** The first gameweek whose matches a player's range is read from. */
  readonly recentFrom: number
  /** No deadline has passed for it yet: the picks are last week's. */
  readonly toCome: boolean
  /** Each player's worth a match he plays, for a gameweek to come. */
  readonly expected: ReadonlyMap<number, number>
  /** Whether each player's status and chance as FPL publishes them are this gameweek's. */
  readonly published: boolean
}

/** The first gameweek a range is read from, for a gameweek numbered `current`. */
export const recentFrom = (current: number): number => Math.max(1, current - RECENT_GAMEWEEKS)

/** Every player in the squads, once: whose logs a forecast reads. */
export const everyone = (...squads: ReadonlyArray<Roster>): Array<number> => [
  ...new Set(squads.flatMap((squad) => squad.picked.map(([, player]) => player.id))),
]

/** His club's matches this gameweek that have not kicked off. */
export const matchesLeft = (player: Fpl.Player, week: Gameweek): number =>
  (week.fixtures.get(player.team) ?? []).filter((o) => !o.started).length

/** `samples` scaled so their mean is `expected`; as they are without one, or without a mean to scale. */
export const centred = (samples: ReadonlyArray<number>, expected: number | undefined): ReadonlyArray<number> => {
  if (expected === undefined) return samples
  const mean = samples.length > 0 ? Stats.fmean(samples) : 0
  if (mean <= 0) return expected > 0 ? [expected] : samples
  return samples.map((s) => Py.round((s * expected) / mean, 2))
}

/** Points from each match he played in the recent gameweeks; his season's points a match where there are none. */
export const recentPoints = (player: Fpl.Player, week: Gameweek): ReadonlyArray<number> => {
  const played = (week.games.get(player.id) ?? []).filter((g) => g.event >= week.recentFrom && g.minutes > 0)
  const samples = played.length > 0 ? played.map((g) => g.points) : player.pointsPerGame > 0 && week.published ? [player.pointsPerGame] : []
  return centred(samples, week.expected.get(player.id))
}

/** FPL's own chance where it publishes one, nought where it rules him out, else how often he played lately. */
export const playingChance = (player: Fpl.Player, week: Gameweek): number => {
  if (week.published && !plays(player)) return 0
  if (week.published && player.chanceOfPlaying !== null) return player.chanceOfPlaying / 100
  const recent = (week.games.get(player.id) ?? []).filter((g) => g.event >= week.recentFrom)
  return recent.length > 0 ? recent.filter((g) => g.minutes > 0).length / recent.length : 1
}

/** The chance a starter adds nothing this gameweek, so a substitute comes on for him. */
export const miss = (player: Fpl.Player, week: Gameweek): number => {
  if (matchesLeft(player, week) === 0) {
    const stat = week.live.get(player.id)
    return stat !== undefined && Fpl.hasPlayed(stat) ? 0 : 1
  }
  return 1 - playingChance(player, week)
}

/** His gameweek as a range: his recent matches, one draw for each match his club has left, and what he has already. */
export const outcomes = (player: Fpl.Player, week: Gameweek): Simulation.Outcomes => {
  const stat = week.live.get(player.id)
  const left = matchesLeft(player, week)
  const samples = recentPoints(player, week)
  const chance = playingChance(player, week)
  return Simulation.outcomes({
    player_id: String(player.id),
    name: player.name,
    projection: Py.round((stat?.points ?? 0) + (samples.length > 0 ? Stats.fmean(samples) * left * chance : 0), 2),
    samples,
    plays: chance,
    floor: stat?.points ?? 0,
    projection_error: FORM_ERROR,
    games: left,
  })
}

/** How many times a starter's points count: his multiplier, or for a gameweek to come, two for the captain. */
export const counted = (pick: Fpl.Pick, week: Gameweek): number => (week.toCome ? (pick.isCaptain ? 2 : 1) : Math.max(pick.multiplier, 1))

/** Bench Boost is on, so all fifteen count: known only once the gameweek's picks are published. */
export const benchBoosted = (squad: Roster, week: Gameweek): boolean => !week.toCome && squad.squad.activeChip === "bboost"

/** A bench player as he counts: only when called on, and drawn apart from the same player in an eleven. */
export const substitute = (drawn: Simulation.Outcomes, called: number, tag: string): Simulation.Outcomes => ({
  ...drawn,
  player_id: `${drawn.player_id}:bench:${tag}`,
  plays: drawn.plays * called,
  floor: drawn.floor * called,
  projection: drawn.projection * called,
})

/** One side's draws: each starter as many times as he counts, then the bench as it would come on. */
export const side = (squad: Roster, week: Gameweek, tag: string): Array<Simulation.Outcomes> => {
  const starters = squad.picked.filter(([pick]) => Fpl.isStarting(pick))
  const bench = squad.picked.filter(([pick]) => !Fpl.isStarting(pick))
  const drawn: Array<Simulation.Outcomes> = []
  for (const [pick, player] of starters) {
    const found = outcomes(player, week)
    for (let i = 0; i < counted(pick, week); i++) drawn.push(found)
  }
  if (benchBoosted(squad, week)) return [...drawn, ...bench.map(([, player]) => outcomes(player, week))]
  const out = bench.map(([, player]) => miss(player, week))
  const chances = substitutionChances(
    starters.map(([, player]) => [player.position, miss(player, week)] as const),
    bench.map(([, player], i) => [player.position, out[i]!] as const),
  )
  for (const [i, [, player]] of bench.entries()) {
    const chance = chances[i]!
    // Coming on already means he plays: what his own draw adds is how often he is called, given that.
    if (chance > 0) drawn.push(substitute(outcomes(player, week), chance / (1 - out[i]!), tag))
  }
  return drawn
}

/** Both sides of the tie, ready to simulate. */
export const matchup = (mine: Roster, theirs: Roster, week: Gameweek, seed: number): Simulation.MatchupInput =>
  Simulation.matchupInput({ mine: side(mine, week, "mine"), theirs: side(theirs, week, "theirs"), seed })

/**
 * A gameweek already played, as it stood at its deadline: both sides as
 * picked for it, each player drawn from his matches before it alone, over
 * every match of it, with nothing yet scored.
 */
export const played = (
  mine: Roster,
  theirs: Roster,
  fixtures: ReadonlyArray<Fpl.Fixture>,
  games: ReadonlyMap<number, ReadonlyArray<Fpl.PlayerGame>>,
  gameweek: number,
  seed: number,
): Simulation.MatchupInput => {
  const clubs = [...mine.picked, ...theirs.picked].map(([, player]) => player.team)
  const week: Gameweek = {
    fixtures: new Map(
      [...fixturesByClub(fixtures, clubs)].map(([club, found]) => [club, found.map((o) => ({ ...o, started: false, finished: false }))]),
    ),
    games: new Map([...games].map(([pid, logs]) => [pid, logs.filter((g) => g.event < gameweek)])),
    live: new Map(),
    recentFrom: recentFrom(gameweek),
    toCome: false,
    expected: new Map(),
    published: false,
  }
  return matchup(mine, theirs, week, seed)
}
