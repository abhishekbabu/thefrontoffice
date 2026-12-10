import { Make, type RoleDependence, type RoleDirection, type RoleTeammate, type Tone } from "@fo/domain"

/**
 * A player's games with a regular teammate and without him: the split every
 * competition reads the same way (`competitions/teammates.py`). Whose absence
 * is worth weighing, and what "left early" means, are the competition's own.
 */

/** One game a player took the field in, as a split reads it. */
export interface Outing {
  /** Which of the club's games, ordered as they were played. */
  readonly game: number
  readonly team: string
  /** On for too little of it to count as having played. */
  readonly partial: boolean
}

/** His games for one club, parted by whether a teammate played them. */
export interface Parted<O extends Outing> {
  readonly without: Array<O>
  readonly alongside: Array<O>
}

/**
 * His games for `team`, parted by whether the teammate missed them (or left
 * early) or played them too; a game the teammate played for another club
 * counts as neither.
 */
export const parted = <O extends Outing>(mine: Iterable<O>, theirs: Iterable<O>, team: string): Parted<O> => {
  const byGame = new Map<number, O>()
  for (const game of theirs) byGame.set(game.game, game)
  const found: Parted<O> = { without: [], alongside: [] }
  for (const game of mine) {
    if (game.team !== team) continue
    const other = byGame.get(game.game)
    if (other !== undefined && other.team !== game.team) continue
    ;(other === undefined || other.partial ? found.without : found.alongside).push(game)
  }
  return found
}

/**
 * Who sat out one of his club's last `recent` games, having played for it
 * before. His club is the one his latest game was for; a club's games are
 * every game any of its players took the field in.
 */
export const recentlyAbsent = <O extends Outing>(appearances: ReadonlyMap<string, ReadonlyArray<O>>, recent: number): Set<string> => {
  const clubGames = new Map<string, Set<number>>()
  for (const played of appearances.values()) {
    for (const game of played) {
      const games = clubGames.get(game.team) ?? new Set<number>()
      games.add(game.game)
      clubGames.set(game.team, games)
    }
  }
  const absent = new Set<string>()
  for (const [pid, played] of appearances) {
    if (played.length === 0) continue
    // `max` by game: the first of the latest, as Python's `max` keeps.
    const latest = played.reduce((best, game) => (game.game > best.game ? game : best))
    const there = new Set(played.filter((game) => game.team === latest.team).map((game) => game.game))
    const first = Math.min(...there)
    const club = [...(clubGames.get(latest.team) ?? [])].sort((a, b) => a - b).slice(-recent)
    if (club.some((game) => game > first && !there.has(game))) absent.add(pid)
  }
  return absent
}

/** '1 game', '3 games'. */
export const games = (count: number): string => (count === 1 ? "1 game" : `${count} games`)

/** 'Without Brock Bowers (TE, O)', or 'With Brock Bowers (TE, Q)' once he is due back. */
export const heading = (back: boolean, name: string, detail: string, ...others: ReadonlyArray<readonly [string, string]>): string => {
  const named = [[name, detail] as const, ...others].map(([who, what]) => `${who} (${what})`).join(", ")
  return `${back ? "With" : "Without"} ${named}`
}

/** Both sides of a split, the sample stated, and the one that counts first. */
export const figures = (
  back: boolean,
  without: string,
  count: number,
  alongside: string | null,
  alongsideCount: number,
  per = "/game",
): string => {
  if (back) {
    const first = alongside !== null ? `${alongside}${per} in ${games(alongsideCount)}` : "never with"
    return `${first} · ${without} without in ${games(count)}`
  }
  const second = alongside !== null ? ` · ${alongside} with` : " · never with"
  return `${without}${per} in ${games(count)}${second}`
}

/** Good where the figure that counts beats the other, a warning where it does not; neutral with nothing to compare. */
export const tone = (back: boolean, without: number, alongside: number | null): Tone => {
  if (alongside === null) return "neutral"
  const [counts, other] = back ? [alongside, without] : [without, alongside]
  return counts > other ? "good" : "warning"
}

/** Which way his role hangs on them, from how much more a game he does without them. */
export const direction = (back: boolean, gain: number | null): RoleDirection => {
  if (gain !== null && gain <= 0) return "leans"
  return back ? "behind" : "boosted"
}

/** A split as the API carries it, its direction read off `gain`, the same in every competition. */
export const dependence = (
  mates: ReadonlyArray<RoleTeammate>,
  options: {
    readonly back: boolean
    readonly label: string
    readonly figures: string
    readonly measure?: string
    readonly without?: number | null
    readonly games?: number
    readonly alongside?: number | null
    readonly alongsideGames?: number
    readonly gain?: number | null
    readonly tone?: Tone
  },
): RoleDependence =>
  Make.roleDependence({
    direction: direction(options.back, options.gain ?? null),
    teammates: [...mates],
    back: options.back,
    measure: options.measure ?? "",
    without: options.without ?? null,
    games: options.games ?? 0,
    alongside: options.alongside ?? null,
    alongside_games: options.alongsideGames ?? 0,
    label: options.label,
    figures: options.figures,
    tone: options.tone ?? "neutral",
  })
