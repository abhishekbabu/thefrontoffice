import type { GridFigure, GridGame, GridPeriod, GridRow, GridStrength, ScheduleGrid } from "./models/Grid"
import type { Match, Slate } from "./models/League"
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
