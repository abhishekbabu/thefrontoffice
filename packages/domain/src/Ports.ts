import type { Effect, Option } from "effect"
import type { CompetitionContext } from "./Ai"
import type { Failure } from "./Errors"
import type { ActivityRow } from "./models/Activity"
import type { Freshness } from "./models/Freshness"
import type { LeagueRef, LeagueSchedule, TeamRef } from "./models/League"
import type { MoveBudget } from "./models/Moves"
import type { PlayerPage } from "./models/Pages"
import type { PlayerCard, PlayerDetail, PlayerRef } from "./models/Players"
import type { Outlook } from "./models/Season"
import type { PlayerQuery } from "./Order"
import type { ScheduleGrid } from "./models/Grid"
import type { Slate } from "./models/League"
import type { UsageTrends } from "./models/Trends"
import type { Summary } from "./models/Week"
import type { Stat } from "./models/Values"
import type { MatchupInput, PlayedMatchup } from "./Simulation"
import type { ProjectedGame, SeasonResults } from "./Played"
import type { PlanInputs } from "./Planning"

/**
 * What a competition provides, as services rather than Protocols
 * (`domain/ports.py`): the core every competition implements, and each
 * optional capability as an `Option` on the provider's record, so a route and
 * the picker's flag both read whether it is there, never which competition it is.
 */

/** Every competition's core: its leagues, their teams, rosters and players. `CompetitionProvider`. */
export interface CompetitionProvider {
  /** How the competition brings a player in: a waiver claim from a pool nobody holds, or a transfer against a market. */
  readonly rosterMove: "waiver" | "transfer"
  /** The week in focus: both sides, the fixtures, and what to do before it locks. */
  readonly summary: (leagueId: string) => Effect.Effect<Summary, Failure>
  /** Every league this account plays in. */
  readonly listLeagues: Effect.Effect<ReadonlyArray<LeagueRef>, Failure>
  /** Everyone in the league, yours first. */
  readonly teams: (leagueId: string) => Effect.Effect<ReadonlyArray<TeamRef>, Failure>
  /** Your roster, one card a player. */
  readonly roster: (leagueId: string) => Effect.Effect<ReadonlyArray<PlayerCard>, Failure>
  /** Another team's roster, in the same columns as yours. */
  readonly rosterOf: (leagueId: string, teamId: string) => Effect.Effect<ReadonlyArray<PlayerCard>, Failure>
  /** The season, the table, the league's moves and the real matches behind the week in focus. */
  readonly schedule: (leagueId: string) => Effect.Effect<LeagueSchedule, Failure>
  /** A window onto the players nobody in the league holds, or the market. */
  readonly freeAgents: (leagueId: string, query: PlayerQuery) => Effect.Effect<PlayerPage, Failure>
  /** Everything worth knowing about one player: his drawer. */
  readonly player: (leagueId: string, playerId: string) => Effect.Effect<PlayerDetail, Failure>
  /**
   * The week gathered and rendered as the text a model reads (`ContextProvider.build_context`). Every
   * competition has one; it is optional here only until each provider is ported with its prompt, and a
   * league whose provider has none is judged and asked about by the Python app.
   */
  readonly buildContext?: (leagueId: string) => Effect.Effect<CompetitionContext, Failure>
}

/** How current a league's pages are, for the banner every page carries. `FreshnessProvider`. */
export interface FreshnessPort {
  readonly freshness: (leagueId: string) => Effect.Effect<Freshness, Failure>
}

/** Anyone in the game whose name holds the text. `PlayerSearchProvider`. */
export interface PlayerSearchPort {
  readonly searchPlayers: (leagueId: string, text: string) => Effect.Effect<ReadonlyArray<PlayerRef>, Failure>
}

/** What is left of the moves to add a player by: adds, budget, transfers, chips. `MoveBudgetProvider`. */
export interface MoveBudgetPort {
  readonly moveBudget: (leagueId: string) => Effect.Effect<ReadonlyArray<MoveBudget>, Failure>
}

/** Any week of the season besides the one in focus, and its real games. `WeekBrowsingProvider`. */
export interface WeekBrowsingPort {
  readonly weekOf: (leagueId: string, week: number) => Effect.Effect<Summary, Failure>
  readonly gamesOf: (leagueId: string, week: number) => Effect.Effect<Slate, Failure>
}

/** Every club's games over the periods from `week`, the one in focus without one. `ScheduleGridProvider`. */
export interface ScheduleGridPort {
  readonly scheduleGrid: (leagueId: string, week?: number) => Effect.Effect<ScheduleGrid, Failure>
}

/** Whose share of the game is moving: yours, and the biggest rising roles. `UsageTrendProvider`. */
export interface UsageTrendPort {
  readonly usageTrends: (leagueId: string) => Effect.Effect<UsageTrends, Failure>
}

/** The league's moves this season, each as the activity shows it: what a manager profile is counted from. */
export interface MoveLog {
  readonly moves: ReadonlyArray<ActivityRow>
  /** The weeks of the season the moves span, the current one included. */
  readonly weeks: number
  /** Every team in the league, named as its moves name it, yours marked. */
  readonly teams: ReadonlyArray<TeamRef>
}

/** Every manager's season of moves. `MoveLogProvider`. */
export interface MoveLogPort {
  readonly moveLog: (leagueId: string) => Effect.Effect<MoveLog, Failure>
}

/** The optional ports answered here, each by its Python name, as the contract's endpoints name them (`Port`). */
/** A roster's next weeks, yours where `teamId` is empty. `OutlookProvider`. */
export interface OutlookPort {
  readonly weeksAhead: (leagueId: string, teamId: string) => Effect.Effect<Outlook, Failure>
}

/**
 * A competition whose week can be simulated: the matchup in focus, ready to
 * play out (`ForecastProvider.matchup_input`); none where there is no
 * opponent, or for `candidates` a competition does not price.
 */
export interface ForecastPort {
  readonly matchupInput: (leagueId: string, candidates?: ReadonlyArray<string>) => Effect.Effect<Option.Option<MatchupInput>, Failure>
  /** Every finished week a matchup can be rebuilt for. */
  readonly playedWeeks: (leagueId: string) => Effect.Effect<ReadonlyArray<number>, Failure>
  /** The matchups of `week`, rebuilt as they stood before it began, with how each ended. */
  readonly playedMatchups: (leagueId: string, week: number) => Effect.Effect<ReadonlyArray<PlayedMatchup>, Failure>
}

/** Your players' games beside what a projection source said before each: `ProjectionHistoryProvider`. */
export interface ProjectionHistoryPort {
  readonly projectedGames: (leagueId: string) => Effect.Effect<readonly [source: string, games: ReadonlyArray<ProjectedGame>], Failure>
}

/** What players have scored since a round, in the competition's own scoring: how a move made has gone. `OutcomeProvider`. */
/** The periods ahead, the moves on offer and the boosts, for the move planner. `MovePlanProvider`. */
export interface MovePlanPort {
  readonly planInputs: (leagueId: string) => Effect.Effect<PlanInputs, Failure>
}

export interface OutcomePort {
  readonly scoredSince: (leagueId: string, playerIds: ReadonlyArray<string>, week: number) => Effect.Effect<Readonly<Record<string, Stat>>, Failure>
}

/** Every week of the regular season settled so far, each team's score, and your lineups. `SeasonResultsProvider`. */
export interface SeasonResultsPort {
  readonly seasonResults: (leagueId: string) => Effect.Effect<SeasonResults, Failure>
}

export interface Ports {
  readonly ProjectionHistoryProvider: ProjectionHistoryPort
  readonly SeasonResultsProvider: SeasonResultsPort
  readonly OutcomeProvider: OutcomePort
  readonly MovePlanProvider: MovePlanPort
  readonly ForecastProvider: ForecastPort
  readonly OutlookProvider: OutlookPort
  readonly FreshnessProvider: FreshnessPort
  readonly PlayerSearchProvider: PlayerSearchPort
  readonly MoveBudgetProvider: MoveBudgetPort
  readonly WeekBrowsingProvider: WeekBrowsingPort
  readonly ScheduleGridProvider: ScheduleGridPort
  readonly UsageTrendProvider: UsageTrendPort
  readonly MoveLogProvider: MoveLogPort
}

/**
 * Every optional port a competition may implement, by its Python name: those
 * answered here (`Ports`) and those the Python app still answers.
 */
export const PORT_NAMES = [
  "WireProvider",
  "OutlookProvider",
  "MovePlanProvider",
  "WeekBrowsingProvider",
  "DayBrowsingProvider",
  "ScheduleGridProvider",
  "TradeMarketProvider",
  "OfferProvider",
  "CounterProvider",
  "ShopProvider",
  "TradeLogProvider",
  "SeasonResultsProvider",
  "RaceProvider",
  "TeamNeedsProvider",
  "MoveLogProvider",
  "PlayerSearchProvider",
  "UsageTrendProvider",
  "PlayerTabProvider",
  "LeagueRefreshProvider",
  "FreshnessProvider",
  "TradeProvider",
  "ForecastProvider",
  "RangeTuningProvider",
  "ProjectionHistoryProvider",
  "MoveBudgetProvider",
] as const

export type PortName = (typeof PORT_NAMES)[number]

/**
 * One competition's provider, built for a request: its core, each port
 * answered here as an `Option`, and the ports it implements that the Python
 * app still answers (`elsewhere`), so what it offers is the union of both.
 */
export interface Provider {
  readonly core: CompetitionProvider
  readonly ports: { readonly [K in keyof Ports]: Option.Option<Ports[K]> }
  readonly elsewhere: ReadonlySet<PortName>
  /**
   * Whether its forecast prices a pickup (`ForecastProvider.matchup_input`
   * with candidates): a wire page that does is the week engine's to answer.
   */
  readonly pricesPickups: boolean
}

/**
 * Each period's projection of each player, by his id, as kept before it was
 * played: `accuracy.ProjectionLog`, on disk under one prefix a competition.
 */
export interface ProjectionLog {
  /** That period's kept projections; none where nothing was kept for it. */
  readonly week: (season: string, week: number) => Effect.Effect<Option.Option<Readonly<Record<string, number>>>>
  /** Keep these as the period's, replacing what was kept for it. */
  readonly keep: (season: string, week: number, projections: Readonly<Record<string, number>>) => Effect.Effect<void, Failure>
}
