import type { GridFigure, GridGame, GridPeriod, GridRow, GridStrength, ScheduleGrid } from "./models/Grid"
import type { ActivityRow } from "./models/Activity"
import type { LeagueSchedule, Match, Outcome, ScheduleRow, Slate, StandingRow, TeamRef } from "./models/League"
import type { FixtureRun } from "./models/Season"
import type { Side, Spot, Summary, WeekResult } from "./models/Week"
import * as Py from "./Py"

/**
 * The week view's, the schedule grid's and the slate's models as a provider
 * builds them: each with the defaults its Pydantic model gives, so a provider
 * names only what it knows (as `Make` does for the rest).
 */

type Fields<A, Required extends keyof A> = Pick<A, Required> & Partial<Omit<A, Required>>

export const gridStrength = (fields: Fields<GridStrength, "rank" | "scale">): GridStrength => ({
  position: fields.position ?? "",
  rank: fields.rank,
  scale: fields.scale,
  detail: fields.detail ?? "",
  tone: fields.tone ?? "neutral",
})

export const gridGame = (fields: Fields<GridGame, "opponent" | "home">): GridGame => ({
  opponent: fields.opponent,
  home: fields.home,
  strength: fields.strength ?? [],
})

export const gridPeriod = (fields: Fields<GridPeriod, "key" | "label">): GridPeriod => ({
  key: fields.key,
  label: fields.label,
  title: fields.title ?? "",
  mark: fields.mark ?? "",
  off: fields.off ?? false,
  yours: fields.yours ?? null,
  theirs: fields.theirs ?? null,
  open: fields.open ?? null,
  fits: fields.fits ?? [],
  facing: fields.facing ?? "",
  against: fields.against ?? {},
})

export const gridRow = (fields: Fields<GridRow, "club" | "games">): GridRow => ({
  club: fields.club,
  yours: fields.yours ?? 0,
  theirs: fields.theirs ?? 0,
  games: fields.games,
  figures: fields.figures ?? {},
  run: fields.run ?? null,
})

export const gridFigure = (fields: Fields<GridFigure, "label" | "hint">): GridFigure => ({
  label: fields.label,
  hint: fields.hint,
  lower_is_better: fields.lower_is_better ?? false,
})

export const scheduleGrid = (fields: Fields<ScheduleGrid, "period">): ScheduleGrid => ({
  period: fields.period,
  periods: fields.periods ?? [],
  rows: fields.rows ?? [],
  figures: fields.figures ?? [],
  positions: fields.positions ?? [],
  groups: fields.groups ?? [],
  numbered: fields.numbered ?? false,
  idle: fields.idle ?? "",
  note: fields.note ?? "",
})

export const spot = (fields: Fields<Spot, "player" | "detail" | "value">): Spot => ({
  player_id: fields.player_id ?? "",
  slot: fields.slot ?? "",
  player: fields.player,
  mark: fields.mark ?? "",
  detail: fields.detail,
  value: fields.value,
  tone: fields.tone ?? "neutral",
  today: fields.today ?? "",
  idle: fields.idle ?? false,
  kickoff: fields.kickoff ?? null,
  scoring: fields.scoring ?? null,
  scored: fields.scored ?? "",
  projection: fields.projection ?? "",
  games_left: fields.games_left ?? null,
  line: fields.line ?? [],
  as_of: fields.as_of ?? null,
  range: fields.range ?? null,
})

export const side = (fields: Fields<Side, "name">): Side => ({
  name: fields.name,
  record: fields.record ?? "",
  detail: fields.detail ?? "",
  points: fields.points ?? "",
  lineup: fields.lineup ?? [],
  bench: fields.bench ?? [],
  open_spots: fields.open_spots ?? 0,
  reserve: fields.reserve ?? [],
  starts_left: fields.starts_left ?? null,
})

export const summary = (fields: Partial<Summary> = {}): Summary => ({
  headline: fields.headline ?? [],
  mine: fields.mine ?? null,
  opponent: fields.opponent ?? null,
  actions: fields.actions ?? null,
  budget: fields.budget ?? [],
  fixtures: fields.fixtures ?? [],
  boosts: fields.boosts ?? null,
  window: fields.window ?? "",
  categories: fields.categories ?? [],
  contest: fields.contest ?? null,
  weeks: fields.weeks ?? null,
  result: fields.result ?? null,
  bracket: fields.bracket ?? null,
  days: fields.days ?? null,
})

/** A points week settled at `mine` to `theirs`: `WeekResult.on_points`. */
export const onPoints = (mine: number, theirs: number): WeekResult => {
  const margin = Py.round(mine - theirs, 2)
  return { outcome: margin > 0 ? "won" : margin < 0 ? "lost" : "drawn", margin, won: null, lost: null, tied: null }
}

export const match = (fields: Fields<Match, "label" | "home" | "away" | "detail">): Match => ({
  label: fields.label,
  home: fields.home,
  away: fields.away,
  detail: fields.detail,
  tone: fields.tone ?? "neutral",
  home_score: fields.home_score ?? null,
  away_score: fields.away_score ?? null,
  kickoff: fields.kickoff ?? null,
  yours: fields.yours ?? [],
  theirs: fields.theirs ?? [],
})

export const slate = (fields: Partial<Slate> = {}): Slate => ({
  games: fields.games ?? [],
  byes: fields.byes ?? [],
  note: fields.note ?? "",
  lineup: fields.lineup ?? [],
  days: fields.days ?? [],
})

export const fixtureRun = (fields: Fields<FixtureRun, "player_id" | "player" | "detail" | "weeks">): FixtureRun => ({
  player_id: fields.player_id,
  player: fields.player,
  detail: fields.detail,
  weeks: fields.weeks,
  flags: fields.flags ?? [],
})

/** How a played matchup ended for the side scoring `mine`: `outcome`. */
export const outcome = (mine: number, theirs: number): Outcome => (mine > theirs ? "won" : mine < theirs ? "lost" : "drawn")

export const scheduleRow = (fields: Fields<ScheduleRow, "label" | "week" | "date">): ScheduleRow => ({
  label: fields.label,
  week: fields.week,
  date: fields.date,
  opponent: fields.opponent ?? "",
  detail: fields.detail ?? "",
  result: fields.result ?? "",
  outcome: fields.outcome ?? null,
  is_current: fields.is_current ?? false,
  marks: fields.marks ?? [],
  playoffs: fields.playoffs ?? false,
  win: fields.win ?? null,
  categories: fields.categories ?? {},
})

export const standingRow = (fields: Fields<StandingRow, "rank" | "name">): StandingRow => ({
  rank: fields.rank,
  name: fields.name,
  detail: fields.detail ?? "",
  record: fields.record ?? "",
  points: fields.points ?? "",
  team_id: fields.team_id ?? "",
  playoffs: fields.playoffs ?? "",
  points_against: fields.points_against ?? "",
  waiver_budget: fields.waiver_budget ?? "",
  waiver_order: fields.waiver_order ?? "",
  is_mine: fields.is_mine ?? false,
})

export const leagueSchedule = (fields: Partial<LeagueSchedule> = {}): LeagueSchedule => ({
  headline: fields.headline ?? [],
  season: fields.season ?? [],
  standings: fields.standings ?? [],
  matches: fields.matches ?? [],
  activity: fields.activity ?? [],
})

export const activityRow = (fields: Fields<ActivityRow, "when" | "who" | "what">): ActivityRow => ({
  when: fields.when,
  who: fields.who,
  what: fields.what,
  detail: fields.detail ?? "",
  is_mine: fields.is_mine ?? false,
  is_opponent: fields.is_opponent ?? false,
  moves: fields.moves ?? [],
  bid: fields.bid ?? "",
  bid_value: fields.bid_value ?? null,
  at: fields.at ?? null,
})

export const teamRef = (fields: Fields<TeamRef, "team_id" | "name">): TeamRef => ({
  team_id: fields.team_id,
  name: fields.name,
  detail: fields.detail ?? "",
  url: fields.url ?? "",
  is_mine: fields.is_mine ?? false,
})
