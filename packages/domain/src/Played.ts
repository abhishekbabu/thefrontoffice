import type { KeptForecast } from "./models/Accuracy"
import type { BenchedStart } from "./models/Luck"

/**
 * A regular season played, as a competition reads it (`domain/models/luck.py`):
 * every team's score each week, and your lineups against the best ones. What
 * luck and lineup efficiency are computed from; never on the wire.
 */

/** One team's week: whom it played, and its points or its figure in each category. */
export interface TeamScore {
  readonly team_id: string
  readonly opponent: string
  readonly points: number | null
  readonly categories: Readonly<Record<string, number>>
}

export const teamScore = (fields: Pick<TeamScore, "team_id"> & Partial<TeamScore>): TeamScore => ({
  opponent: "",
  points: null,
  categories: {},
  ...fields,
})

/** One week settled: each team's score, and yours with the best lineups or a healthy roster where read. */
export interface PlayedWeek {
  readonly week: number
  readonly scores: ReadonlyArray<TeamScore>
  readonly best: TeamScore | null
  readonly healthy: TeamScore | null
}

/** Your lineup in one period against the best one: what each scored, and who sat. */
export interface LineupPeriod {
  readonly week: number
  readonly scored: number
  readonly best: number
  readonly benched: ReadonlyArray<BenchedStart>
  readonly inferred: boolean
}

/** One player's games missed hurt in one week. */
export interface MissedGames {
  readonly week: number
  readonly player_id: string
  readonly player: string
  readonly missed: number
  readonly started: number
  readonly lost: number
}

/** One category a week is won on (`ScoredCategory`): what luck compares where weeks are won on categories. */
export interface ScoredCategory {
  readonly name: string
  readonly fewer_wins: boolean
}

/** One finished week's matchups replayed after the fact: each chance beside its result, and yours kept whole. */
export interface ReplayedWeek {
  readonly week: number
  readonly calls: ReadonlyArray<readonly [number, number]>
  readonly yours: KeptForecast | null
}

/** One player's game: what a projection source said before it, and what he scored. */
export interface ProjectedGame {
  readonly player_id: string
  readonly player: string
  readonly position: string
  readonly week: number
  readonly projected: number
  readonly scored: number
}

/** Every week settled so far, and your lineups where they can be read. */
export interface SeasonResults {
  readonly mine: string
  readonly names: ReadonlyMap<string, string>
  readonly weeks: ReadonlyArray<PlayedWeek>
  readonly categories: ReadonlyArray<ScoredCategory>
  readonly lineups: ReadonlyArray<LineupPeriod> | null
  readonly unit: "starts" | "pts"
  readonly median: boolean
  readonly missed: ReadonlyArray<MissedGames> | null
}
