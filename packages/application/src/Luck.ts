/**
 * Luck and lineup efficiency over the season played (`application/luck.py`):
 * all-play, expected wins, and what the bench held. A week won on points
 * compares points, one won on categories the categories each side wins.
 */
import {
  type Absence,
  type BenchedStart,
  type Fortune,
  type InjuryCost,
  type LineupCost,
  type LineupEfficiency,
  type Played,
  Py,
  type SeasonLuck,
  type TeamLuck,
  type WinLoss,
} from "@fo/domain"

type TeamScore = Played.TeamScore
type PlayedWeek = Played.PlayedWeek
type SeasonResults = Played.SeasonResults

/** The wins over or under expectation at which a season reads as lucky or unlucky: half a week's result. */
export const LUCKY = 0.5

export type Result = "win" | "loss" | "tie"

const RANK: Readonly<Record<Result, number>> = { loss: 0, tie: 1, win: 2 }

const compare = (a: number, b: number): Result => (a > b ? "win" : a < b ? "loss" : "tie")

const NONE: WinLoss = { wins: 0, losses: 0, ties: 0 }

const add = (record: WinLoss, outcome: Result): WinLoss => ({
  wins: record.wins + (outcome === "win" ? 1 : 0),
  losses: record.losses + (outcome === "loss" ? 1 : 0),
  ties: record.ties + (outcome === "tie" ? 1 : 0),
})

const winsOf = (record: WinLoss) => record.wins + record.ties / 2

/** How `mine` fared against `theirs` in each category both have a figure in, by its name. */
export const byCategory = (mine: TeamScore, theirs: TeamScore, categories: ReadonlyArray<Played.ScoredCategory>): Map<string, Result> => {
  const found = new Map<string, Result>()
  for (const category of categories) {
    const a = mine.categories[category.name]
    const b = theirs.categories[category.name]
    if (a === undefined || b === undefined) continue
    found.set(category.name, category.fewer_wins ? compare(b, a) : compare(a, b))
  }
  return found
}

/** How `mine` fared against `theirs` in the same week: on points, or on categories; none with nothing to compare. */
export const result = (mine: TeamScore, theirs: TeamScore, categories: ReadonlyArray<Played.ScoredCategory>): Result | null => {
  if (categories.length === 0) return mine.points === null || theirs.points === null ? null : compare(mine.points, theirs.points)
  const each = [...byCategory(mine, theirs, categories).values()]
  return each.length > 0 ? compare(each.filter((o) => o === "win").length, each.filter((o) => o === "loss").length) : null
}

/** Each team's record in `week` had it played every other team that week. */
export const allPlay = (week: PlayedWeek, categories: ReadonlyArray<Played.ScoredCategory>): Map<string, WinLoss> =>
  new Map(
    week.scores.map((mine) => {
      let record = NONE
      for (const theirs of week.scores) {
        const outcome = theirs.team_id !== mine.team_id ? result(mine, theirs, categories) : null
        if (outcome !== null) record = add(record, outcome)
      }
      return [mine.team_id, record] as const
    }),
  )

/** Each team's result against the week's median, in a league that plays it: a win in the top half. */
export const medianResults = (week: PlayedWeek): Map<string, Result> => {
  const points = week.scores.flatMap((s) => (s.points === null ? [] : [[s.team_id, s.points] as const]))
  if (points.length === 0) return new Map()
  const ordered = points.map(([, p]) => p).sort((a, b) => a - b)
  const half = Math.floor(ordered.length / 2)
  const middle = ordered.length % 2 === 1 ? ordered[half]! : (ordered[half - 1]! + ordered[half]!) / 2
  return new Map(points.map(([team, p]) => [team, compare(p, middle)] as const))
}

/** What wins over expectation add up to: lucky or unlucky past half a week's result, else even. */
export const fortune = (luck: number): Fortune => (luck >= LUCKY ? "lucky" : luck <= -LUCKY ? "unlucky" : "even")

/** Your lineups' total against the best ones' over every period played. */
export const efficiency = (periods: ReadonlyArray<Played.LineupPeriod>, unit: "starts" | "pts"): LineupEfficiency => {
  const scored = Py.round(Py.sum(periods.map((p) => p.scored)), 2)
  const best = Py.round(Py.sum(periods.map((p) => p.best)), 2)
  return { unit, scored, best, share: best > 0 ? Py.round(scored / best, 4) : null, categories: null }
}

/** What the bench held, one row per week and player, the most first. */
export const benched = (periods: ReadonlyArray<Played.LineupPeriod>): Array<BenchedStart> => {
  const rows = new Map<string, BenchedStart>()
  for (const period of periods) {
    for (const row of period.benched) {
      const key = `${row.week}\u0000${row.player_id}\u0000${row.armband}`
      const held = rows.get(key)
      rows.set(key, held === undefined ? row : { ...held, lost: Py.round(held.lost + row.lost, 2), times: held.times + row.times, day: null })
    }
  }
  return Py.sorted(rows.values(), (r) => [-r.lost, -r.week, r.player.toLowerCase()])
}

/** Your week with a different roster: the best lineups, or a healthy one; none where it cannot be had. */
type Other = (week: PlayedWeek, mine: TeamScore) => TeamScore | null

/**
 * Each week you played somebody against the same week with the `other`
 * roster: the result each way, the categories it nets you, and what it adds.
 */
export const weekCosts = (
  results: SeasonResults,
  other: Other,
  inferred: ReadonlySet<number> = new Set(),
): Array<readonly [LineupCost, number, number]> => {
  const costs: Array<readonly [LineupCost, number, number]> = []
  for (const week of results.weeks) {
    const byId = new Map(week.scores.map((s) => [s.team_id, s] as const))
    const mine = byId.get(results.mine)
    const theirs = mine !== undefined ? byId.get(mine.opponent) : undefined
    const changed = mine !== undefined ? other(week, mine) : null
    if (mine === undefined || theirs === undefined || changed === null) continue
    const was = result(mine, theirs, results.categories)
    const could = result(changed, theirs, results.categories)
    if (was === null || could === null) continue
    const before = byCategory(mine, theirs, results.categories)
    const after = byCategory(changed, theirs, results.categories)
    const flipped = [...after].filter(([name, o]) => o === "win" && before.get(name) !== "win").map(([name]) => name)
    const net = Math.max(0, [...after.values()].filter((o) => o === "win").length - [...before.values()].filter((o) => o === "win").length)
    const added = results.categories.length > 0 ? net : (changed.points ?? 0) - (mine.points ?? 0)
    costs.push([{ week: week.week, was, could, categories: flipped, inferred: inferred.has(week.week) }, net, added] as const)
  }
  return costs
}

/** Each week you played somebody, against the same week had every lineup in it been the best one. */
export const lineupCosts = (results: SeasonResults) => {
  const gained = new Map<number, number>()
  const inferred = new Set<number>()
  for (const period of results.lineups ?? []) {
    gained.set(period.week, (gained.get(period.week) ?? 0) + (period.best - period.scored))
    if (period.inferred) inferred.add(period.week)
  }
  const best: Other = (week, mine) => {
    if (results.categories.length > 0) return week.best
    if (mine.points === null || results.lineups === null) return null
    return { ...mine, points: mine.points + (gained.get(week.week) ?? 0) }
  }
  return weekCosts(results, best, inferred)
}

/** Each player's weeks out hurt summed, the most games a healthy lineup would have started first. */
export const absences = (missed: ReadonlyArray<Played.MissedGames>, byPoints: boolean): Array<Absence> => {
  const rows = new Map<string, Absence>()
  for (const row of missed) {
    const held = rows.get(row.player_id) ?? { player_id: row.player_id, player: row.player, missed: 0, started: 0, lost: byPoints ? 0 : null }
    rows.set(row.player_id, {
      ...held,
      missed: held.missed + row.missed,
      started: held.started + row.started,
      lost: held.lost !== null ? Py.round(held.lost + row.lost, 2) : null,
    })
  }
  return Py.sorted(
    [...rows.values()].filter((r) => r.missed > 0),
    (r) => [-r.started, -r.missed, r.player.toLowerCase()],
  )
}

/** What players out hurt cost your weeks; none where the provider cannot read who was, or you played nobody. */
export const injuryCost = (results: SeasonResults): InjuryCost | null => {
  if (results.missed === null) return null
  const costs = weekCosts(results, (week) => week.healthy)
  if (costs.length === 0) return null
  return {
    unit: results.categories.length > 0 ? "cats" : "pts",
    weeks: costs.length,
    lost: Py.round(Py.sum(costs.map(([, , added]) => added)) / costs.length, 2),
    flipped: costs.filter(([cost]) => RANK[cost.could] > RANK[cost.was]).map(([cost]) => cost),
    absences: absences(results.missed, results.categories.length === 0),
  }
}

/**
 * Every team's record, all-play record and luck over the weeks played, and
 * your lineups against the best: `season_luck`.
 */
export const seasonLuck = (results: SeasonResults): SeasonLuck => {
  const records = new Map<string, WinLoss>()
  const plays = new Map<string, WinLoss>()
  const expected = new Map<string, number>()
  for (const week of results.weeks) {
    const everyone = allPlay(week, results.categories)
    const medians = results.median ? medianResults(week) : new Map<string, Result>()
    const byId = new Map(week.scores.map((s) => [s.team_id, s] as const))
    for (const score of week.scores) {
      const weekly = everyone.get(score.team_id)!
      const sofar = plays.get(score.team_id) ?? NONE
      plays.set(score.team_id, { wins: sofar.wins + weekly.wins, losses: sofar.losses + weekly.losses, ties: sofar.ties + weekly.ties })
      const opponent = byId.get(score.opponent)
      const outcome = opponent !== undefined ? result(score, opponent, results.categories) : null
      if (outcome === null) continue
      const median = medians.get(score.team_id)
      const games = weekly.wins + weekly.losses + weekly.ties
      for (const each of median !== undefined ? [outcome, median] : [outcome]) {
        records.set(score.team_id, add(records.get(score.team_id) ?? NONE, each))
        expected.set(score.team_id, (expected.get(score.team_id) ?? 0) + (games > 0 ? winsOf(weekly) / games : 0.5))
      }
    }
  }
  const costs = lineupCosts(results)
  const teams: Array<TeamLuck> = [...results.names].map(([teamId, name]) => {
    const record = records.get(teamId) ?? null
    const wins = expected.get(teamId)
    return {
      team_id: teamId,
      name,
      mine: teamId === results.mine,
      record,
      all_play: plays.get(teamId) ?? NONE,
      expected_wins: record !== null && wins !== undefined ? Py.round(wins, 2) : null,
      luck: record !== null ? Py.round(winsOf(record) - (wins ?? 0), 2) : null,
    }
  })
  const ordered = Py.sorted(teams, (t) => [t.luck === null, -(t.luck ?? 0), t.name.toLowerCase()])
  const mine = ordered.find((t) => t.mine)
  let lineup: LineupEfficiency | null = null
  if (results.lineups !== null) {
    lineup = efficiency(results.lineups, results.unit)
    if (results.categories.length > 0 && results.weeks.some((w) => w.best !== null)) {
      lineup = { ...lineup, categories: costs.reduce((total, [, net]) => total + net, 0) }
    }
  }
  return {
    weeks: results.weeks.length,
    through: results.weeks.length > 0 ? Math.max(...results.weeks.map((w) => w.week)) : null,
    fortune: mine !== undefined && mine.luck !== null ? fortune(mine.luck) : null,
    teams: ordered,
    lineup,
    benched: benched(results.lineups ?? []),
    costs: costs.filter(([cost]) => cost.categories.length > 0 || cost.could !== cost.was).map(([cost]) => cost),
    injuries: injuryCost(results),
  }
}
