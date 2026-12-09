import type { DateTime } from "effect"
import { Py } from "@fo/domain"

/**
 * The Fantasy Premier League game as this client reads it: `platforms/fpl/types.py`.
 *
 * Money is in tenths of a million throughout, the unit the API uses: a
 * `now_cost` of 40 is £4.0m, converted only for display.
 */

/** `element_type` to the abbreviation FPL shows. */
export const POSITIONS: Readonly<Record<number, string>> = { 1: "GKP", 2: "DEF", 3: "MID", 4: "FWD" }

/** How many of each position a legal starting eleven may hold, fixed by the rules of the game. */
export const FORMATION_LIMITS: Readonly<Record<string, readonly [number, number]>> = {
  GKP: [1, 1],
  DEF: [3, 5],
  MID: [2, 5],
  FWD: [1, 3],
}

export const STARTING_SIZE = 11
export const SQUAD_SIZE = 15

/** `status` on an element, as a manager reads it. */
export const STATUS_LABELS: Readonly<Record<string, string>> = {
  a: "",
  d: "doubtful",
  i: "injured",
  s: "suspended",
  u: "unavailable",
  n: "not in squad",
}

/** An API money value for display: 105 is '£10.5m'. */
export const asMillions = (tenths: number): string => `£${Py.fixed(tenths / 10, 1)}m`

/** One Premier League club, as the bootstrap names it. */
export interface Club {
  /** Three letters, which is what a player carries and a table shows. */
  readonly shortName: string
  readonly name: string
  /** The club's id in the league's media library, which its crest is filed under. */
  readonly code: number
}

/** One of the 38 scoring periods. */
export interface Gameweek {
  readonly id: number
  readonly name: string
  /** Transfers made after this do not count for the gameweek. */
  readonly deadline: DateTime.Utc
  readonly isCurrent: boolean
  readonly finished: boolean
  readonly averageScore: number
}

/** One footballer, as the game scores them. */
export interface Player {
  readonly id: number
  /** The short name FPL displays, e.g. 'Haaland'. */
  readonly name: string
  /** First and second name joined, for matching a name a user typed. */
  readonly fullName: string
  readonly position: string
  /** Three-letter club abbreviation, e.g. 'ARS'. */
  readonly team: string
  /** Current price in tenths of a million. */
  readonly cost: number
  /** The game's own projection for the next gameweek (`ep_next`). */
  readonly expectedPoints: number
  /** Its projection for the gameweek being played (`ep_this`). */
  readonly expectedThis: number
  readonly form: number
  readonly pointsPerGame: number
  readonly totalPoints: number
  /** Ownership percentage across all managers. */
  readonly selectedBy: number
  readonly status: string
  readonly news: string
  /** Percentage, or null when the game has published no doubt. */
  readonly chanceOfPlaying: number | null
  readonly minutes: number
  readonly starts: number
  readonly goals: number
  readonly assists: number
  readonly cleanSheets: number
  readonly goalsConceded: number
  readonly saves: number
  readonly bonus: number
  /** BPS: the raw score bonus is awarded from. */
  readonly bonusPoints: number
  readonly yellowCards: number
  readonly redCards: number
  readonly penaltiesOrder: number | null
  readonly cornersOrder: number | null
  readonly freekicksOrder: number | null
  /** This gameweek's move, in tenths of a million. */
  readonly priceChange: number
  readonly transfersIn: number
  readonly transfersOut: number
  readonly expectedGoals: number
  readonly expectedAssists: number
  readonly expectedGoalInvolvements: number
  readonly expectedGoalsConceded: number
  readonly ictIndex: number
  /** Opta's own id, which the photo CDN is keyed by. */
  readonly code: number
  /** His price when the season opened; null where the catalog does not say. */
  readonly startCost: number | null
  /** When `news` was last set; null where there is no news. */
  readonly newsAdded: DateTime.Utc | null
  readonly defensiveContribution: number
  readonly defensiveContributionPer90: number
  /** How far he is towards his next price move: a rise at +100, a fall at -100. */
  readonly priceProgress: number
  /** Where FPL projects that progress after the next overnight update; null where it projects nothing. */
  readonly priceTonight: number | null
  /** Until when his price cannot move; null while it can. */
  readonly priceLockedUntil: DateTime.Utc | null
}

/** A short flag for a player, empty when he is fully fit: `Player.availability`. */
export const availability = (player: Player): string => {
  const label = STATUS_LABELS[player.status] ?? player.status
  if (player.chanceOfPlaying !== null && player.chanceOfPlaying < 100) {
    return `${label || "doubt"} ${player.chanceOfPlaying}%`.trim()
  }
  return label
}

/** One of the fifteen slots in a manager's squad for a gameweek. */
export interface Pick {
  readonly element: number
  /** 1-11 are the starting eleven, 12-15 the bench in substitution order. */
  readonly position: number
  /** 0 on the bench, 1 starting, 2 captained, 3 under the triple-captain chip. */
  readonly multiplier: number
  readonly isCaptain: boolean
  readonly isViceCaptain: boolean
}

export const isStarting = (pick: Pick): boolean => pick.position <= STARTING_SIZE

/** A manager's fifteen for one gameweek, with the money behind it. */
export interface Squad {
  readonly gameweek: number
  readonly picks: ReadonlyArray<Pick>
  /** Unspent money in tenths of a million. */
  readonly bank: number
  /** Squad value in tenths of a million, excluding the bank. */
  readonly value: number
  readonly transfersMade: number
  readonly transfersCost: number
  readonly pointsOnBench: number
  readonly activeChip: string
  /** The substitutions the game made, each the element brought on and the one taken off. */
  readonly automaticSubs: ReadonlyArray<readonly [number, number]>
}

/** One row of a manager's season history. */
export interface GameweekResult {
  readonly event: number
  readonly points: number
  readonly transfersMade: number
  readonly transfersCost: number
}

/** A league the manager is in, of either format. */
export interface MiniLeague {
  readonly id: number
  readonly name: string
  readonly rank: number
  /** FPL marks invitational leagues 'x' and its own global ones 's'. */
  readonly isPrivate: boolean
  /** How many managers are in it; absent for head-to-head. */
  readonly rankCount: number | null
  readonly isH2h: boolean
}

/** A manager's team. */
export interface Entry {
  readonly entryId: number
  readonly name: string
  readonly manager: string
  readonly overallPoints: number
  readonly overallRank: number
  readonly currentEvent: number
  readonly leagues: ReadonlyArray<MiniLeague>
}

/** One head-to-head tie: who you are playing, and the score so far. */
export interface H2HMatch {
  readonly opponentEntry: number
  readonly opponentName: string
  readonly myPoints: number
  readonly opponentPoints: number
}

/** One entry in a mini-league table, of either format. */
export interface TableRow {
  readonly rank: number
  readonly entry: number
  readonly entryName: string
  readonly manager: string
  /** What the table is sorted on: league points in h2h, FPL points in classic. */
  readonly total: number
  readonly played: number
  readonly won: number
  readonly drawn: number
  readonly lost: number
  /** Only h2h tables carry this. */
  readonly pointsFor: number
}

/** A row's record: empty for a classic league, which has no results. */
export const record = (row: TableRow): string => (row.played ? `${row.won}W ${row.drawn}D ${row.lost}L` : "")

/** Who a club faces in one match, seen from that club's side. */
export interface Opponent {
  readonly club: string
  /** The game's 1-5 rating of the match for the club facing this opponent. */
  readonly difficulty: number
  readonly home: boolean
  readonly started: boolean
  readonly finished: boolean
  readonly kickoff: DateTime.Utc | null
}

/** One match, with the difficulty rating the game assigns each side. */
export interface Fixture {
  /** Null for a match not yet assigned to a gameweek. */
  readonly event: number | null
  readonly home: string
  readonly away: string
  readonly homeDifficulty: number
  readonly awayDifficulty: number
  readonly kickoff: DateTime.Utc | null
  readonly started: boolean
  readonly finished: boolean
  readonly homeScore: number
  readonly awayScore: number
}

/** Who `team` faces in `fixture`, at what difficulty, and whether at home; null where it is not in it. */
export const opponentOf = (fixture: Fixture, team: string): Opponent | null => {
  const { started, finished, kickoff } = fixture
  if (team === fixture.home) return { club: fixture.away, difficulty: fixture.homeDifficulty, home: true, started, finished, kickoff }
  if (team === fixture.away) return { club: fixture.home, difficulty: fixture.awayDifficulty, home: false, started, finished, kickoff }
  return null
}

/** What a player returned in a season that has finished. */
export interface PastSeason {
  /** As FPL labels it, e.g. '2025/26'. */
  readonly season: string
  readonly totalPoints: number
  readonly minutes: number
  readonly starts: number
  readonly goals: number
  readonly assists: number
  readonly cleanSheets: number
  readonly goalsConceded: number
  readonly saves: number
  readonly bonus: number
  readonly expectedGoals: number
  readonly expectedAssists: number
  readonly startCost: number
  readonly endCost: number
  readonly defensiveContribution: number
}

/** Per start rather than per appearance. */
export const pastPointsPerGame = (season: PastSeason): number => (season.starts ? season.totalPoints / season.starts : 0)

/** One match his club has played this season while he was on its books. */
export interface PlayerGame {
  readonly event: number
  readonly opponent: string
  readonly home: boolean
  readonly points: number
  readonly minutes: number
  readonly goals: number
  readonly assists: number
  readonly cleanSheets: number
  readonly goalsConceded: number
  readonly saves: number
  readonly bonus: number
  readonly defensiveContribution: number
  readonly expectedGoals: number
  readonly expectedAssists: number
}

/** What one player's own page holds beyond the catalog, oldest first. */
export interface PlayerSummary {
  readonly games: ReadonlyArray<PlayerGame>
  readonly past: ReadonlyArray<PastSeason>
}

/** What one player has done in the gameweek being played. */
export interface LiveStat {
  readonly points: number
  readonly minutes: number
  /** His club's matches that gameweek: two in a double, none in a blank. */
  readonly matches: number
  readonly bonus: number
  /** His expected goal involvements (xGI). */
  readonly involvements: number
  readonly starts: number
  /** Points from defensive contributions. */
  readonly defending: number
}

export const hasPlayed = (stat: LiveStat): boolean => stat.minutes > 0

export const liveStat = (fields: Partial<LiveStat> & Pick2<LiveStat, "points" | "minutes">): LiveStat => ({
  matches: 0,
  bonus: 0,
  involvements: 0,
  starts: 0,
  defending: 0,
  ...fields,
})

type Pick2<A, K extends keyof A> = { readonly [P in K]: A[P] }

/** The game's own names for the chips, and what a manager calls them. */
export const CHIP_NAMES: Readonly<Record<string, string>> = {
  wildcard: "Wildcard",
  freehit: "Free Hit",
  bboost: "Bench Boost",
  "3xc": "Triple Captain",
  manager: "Assistant Manager",
}

/** `str.title()` for a chip's key. */
const title = (name: string) => name.replace(/[A-Za-z]+/g, (word) => word[0]!.toUpperCase() + word.slice(1).toLowerCase())

/** What a manager calls a chip. */
export const chipLabel = (name: string): string => CHIP_NAMES[name] ?? title(name)

/** One chip, and the window of gameweeks it can be played in. */
export interface Chip {
  readonly name: string
  readonly startEvent: number
  readonly stopEvent: number
}

export const covers = (chip: Chip, gameweek: number): boolean => chip.startEvent <= gameweek && gameweek <= chip.stopEvent

/** One transfer a manager made. */
export interface TransferMade {
  readonly elementIn: number
  /** What he was bought for, in tenths of a million. */
  readonly elementInCost: number
  readonly elementOut: number
  readonly event: number
  readonly time: DateTime.Utc
  /** When, as the wire carries it: to the microsecond FPL stamps it with. */
  readonly at: string
}

/** A chip this manager has already spent, and the week they spent it. */
export interface ChipPlay {
  readonly name: string
  readonly event: number
}
