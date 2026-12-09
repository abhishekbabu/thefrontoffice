import type { PlayerComparison, PlayerDetail, ProjectionRecord, StatRow, StatTable } from "./models/Players"
import type { FixtureRun, FixtureWeek, Opposition, Outlook } from "./models/Season"

/**
 * A player's drawer, a comparison and the weeks ahead as a provider builds
 * them: each with the defaults its Pydantic model gives, as `Make` does for
 * rows, so a provider names only what it knows.
 */

type Fields<A, Required extends keyof A> = Pick<A, Required> & Partial<Omit<A, Required>>

/** What a cell reads where its column has no answer: `NOT_APPLICABLE`. */
export const NOT_APPLICABLE = "N/A"

/** A source's record on one player. */
export const projectionRecord = (fields: ProjectionRecord): ProjectionRecord => ({ ...fields })

/** One line of a table across every column. */
export const statRow = (fields: Fields<StatRow, "label" | "values">): StatRow => ({
  label: fields.label,
  values: [...fields.values],
  tone: fields.tone ?? "neutral",
  better: fields.better ?? null,
  best: fields.best ?? [],
})

/** A table under a heading, in one of a drawer's tabs. */
export const statTable = (fields: Fields<StatTable, "title">): StatTable => ({
  title: fields.title,
  tab: fields.tab ?? "",
  columns: fields.columns ?? [],
  rows: fields.rows ?? [],
  absent: fields.absent ?? NOT_APPLICABLE,
})

/** Everything worth knowing about one player. */
export const playerDetail = (fields: Fields<PlayerDetail, "player_id" | "name" | "position">): PlayerDetail => ({
  player_id: fields.player_id,
  name: fields.name,
  position: fields.position,
  team: fields.team ?? "",
  team_name: fields.team_name ?? "",
  team_logo_url: fields.team_logo_url ?? "",
  headline: fields.headline ?? "",
  headline_label: fields.headline_label ?? "",
  note: fields.note ?? "",
  note_date: fields.note_date ?? "",
  url: fields.url ?? "",
  image_url: fields.image_url ?? "",
  expected_return: fields.expected_return ?? null,
  dependences: fields.dependences ?? [],
  tone: fields.tone ?? "neutral",
  rank: fields.rank ?? "",
  track_record: fields.track_record ?? [],
  market: fields.market ?? null,
  available: fields.available ?? false,
  owner: fields.owner ?? "",
  owner_id: fields.owner_id ?? "",
  playoff_run: fields.playoff_run ?? null,
  tabs: fields.tabs ?? [],
  groups: fields.groups ?? [],
  tables: fields.tables ?? [],
  moves: fields.moves ?? [],
  moves_tab: fields.moves_tab ?? "",
  latest: fields.latest ?? null,
  news_tab: fields.news_tab ?? "",
  deferred: fields.deferred ?? [],
})

/** Players side by side. */
export const playerComparison = (fields: PlayerComparison): PlayerComparison => ({ ...fields })

/** The club faced in one match. */
export const opposition = (fields: Opposition): Opposition => ({ ...fields })

/** One club's matches in one week. */
export const fixtureWeek = (fields: Fields<FixtureWeek, "week">): FixtureWeek => ({ week: fields.week, games: fields.games ?? [] })

/** One player's run of fixtures. */
export const fixtureRun = (fields: Fields<FixtureRun, "player_id" | "player" | "weeks">): FixtureRun => ({
  player_id: fields.player_id,
  player: fields.player,
  detail: fields.detail ?? "",
  weeks: fields.weeks,
  flags: fields.flags ?? [],
})

/** A roster's weeks ahead. */
export const outlook = (fields: Partial<Outlook> = {}): Outlook => ({
  usual: fields.usual ?? null,
  measure: fields.measure ?? "proj",
  weeks: fields.weeks ?? [],
  run_weeks: fields.run_weeks ?? [],
  runs: fields.runs ?? [],
  clear: fields.clear ?? 0,
  warnings: fields.warnings ?? [],
})
