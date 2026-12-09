import { Details, type FixtureRun, type FixtureWeek, Make, type Opposition, type Outlook, Py, type Stat } from "@fo/domain"
import { Fpl } from "@fo/platforms"
import { DateTime } from "effect"
import { HARD_FIXTURE } from "./League"
import { players, type Roster } from "./Rules"

/**
 * The gameweeks ahead for one squad: each player's run of fixtures, and the
 * weeks that blank or double (`premier_league/outlook.py`). Only a player with
 * something to act on gets a row; everybody else is a count.
 */

/** How far ahead the grid reads. */
export const RUN_WEEKS = 5

/** Hard fixtures in the five that earn a player his row. */
export const HARD_RUN = 3

/** Each club's matches in each gameweek, by `week|club`, in kickoff order. */
export type Ticker = ReadonlyMap<string, ReadonlyArray<Opposition>>

const at = (week: number, club: string) => `${week}|${club}`

/** Every club's matches by gameweek, from the season's fixture list; a match with no gameweek yet is left out. */
export const ticker = (fixtures: Iterable<Fpl.Fixture>): Ticker => {
  const by = new Map<string, Array<Opposition>>()
  const add = (key: string, opposition: Opposition) => by.set(key, [...(by.get(key) ?? []), opposition])
  // A match with a gameweek but no kickoff yet sorts after every match that has one.
  const ordered = Py.sorted(
    [...fixtures].filter((f) => f.event !== null),
    (f) => (f.kickoff === null ? Number.MAX_VALUE : DateTime.toEpochMillis(f.kickoff)),
  )
  for (const f of ordered) {
    const week = f.event ?? 0
    add(at(week, f.home), Details.opposition({ opponent: f.away, home: true, difficulty: f.homeDifficulty }))
    add(at(week, f.away), Details.opposition({ opponent: f.home, home: false, difficulty: f.awayDifficulty }))
  }
  return by
}

/** One club's matches in each of `weeks`, a blank included as a week with none. */
export const runOf = (club: string, weeks: Iterable<number>, by: Ticker): ReadonlyArray<FixtureWeek> =>
  [...weeks].map((week) => Details.fixtureWeek({ week, games: [...(by.get(at(week, club)) ?? [])] }))

/** The gameweeks the grid covers: `RUN_WEEKS` from `first`, stopping at the season's `last`. */
export const weeksFrom = (first: number, last: number): ReadonlyArray<number> => {
  const found: Array<number> = []
  for (let week = first; week < Math.min(first + RUN_WEEKS, last + 1); week++) found.push(week)
  return found
}

/** What in his run is worth acting on, soonest first: blanks, doubles, a hard stretch, a doubt. */
export const flags = (player: Fpl.Player, run: ReadonlyArray<FixtureWeek>): ReadonlyArray<string> => {
  const found = run.filter((w) => w.games.length !== 1).map((w) => (w.games.length === 0 ? `blank GW${w.week}` : `double GW${w.week}`))
  const hard = run.reduce((count, w) => count + w.games.filter((g) => g.difficulty >= HARD_FIXTURE).length, 0)
  if (hard >= HARD_RUN) found.push(`${hard} hard`)
  const status = Fpl.availability(player)
  if (status) found.push(status)
  return found
}

/** Each week a blank or a double lands on the squad, naming who. */
export const warnings = (runs: ReadonlyArray<FixtureRun>, weeks: ReadonlyArray<number>): ReadonlyArray<Stat> =>
  weeks.flatMap((week, i) => {
    const blank = runs.filter((run) => run.weeks[i]?.games.length === 0).map((run) => run.player)
    const double = runs.filter((run) => (run.weeks[i]?.games.length ?? 0) > 1).map((run) => run.player)
    return [
      ...(blank.length > 0 ? [Make.stat({ label: `GW${week}`, value: `${blank.length} blank: ${blank.join(", ")}`, tone: "warning" })] : []),
      ...(double.length > 0 ? [Make.stat({ label: `GW${week}`, value: `${double.length} double: ${double.join(", ")}`, tone: "good" })] : []),
    ]
  })

/** The squad's runs over `weeks`: a row for each player with something to act on, and each week that blanks or doubles. */
export const outlook = (squad: Roster, fixtures: Iterable<Fpl.Fixture>, weeks: ReadonlyArray<number>): Outlook => {
  if (weeks.length === 0) return Details.outlook()
  const by = ticker(fixtures)
  const runs = players(squad).map((player) => {
    const run = runOf(player.team, weeks, by)
    return Details.fixtureRun({
      player_id: String(player.id),
      player: player.name,
      detail: `${player.position} · ${player.team}`,
      weeks: [...run],
      flags: [...flags(player, run)],
    })
  })
  const flagged = runs.filter((run) => run.flags.length > 0)
  return Details.outlook({ run_weeks: [...weeks], runs: flagged, clear: runs.length - flagged.length, warnings: [...warnings(runs, weeks)] })
}
