import { type GridGame, type GridRow, type GridStrength, type ScheduleGrid, Shapes, type Tone } from "@fo/domain"
import type { Fpl } from "@fo/platforms"
import * as Grid from "../shared/ScheduleGrid"

/**
 * FPL's fixture ticker as a schedule grid (`premier_league/grid.py`): every
 * club's next gameweeks, each match at FPL's own difficulty for the side
 * playing it, with blanks, doubles and the difficulty summed.
 */

/** Gameweeks the ticker shows: the one asked for and five after it. */
export const AHEAD = 6

/** FPL's difficulty runs 1 (easiest) to 5 (hardest). */
export const SCALE = 5

/** FPL's own colours, in words: 1-2 easy, 4-5 hard, 3 neither. */
export const tone = (difficulty: number): Tone => (difficulty <= 2 ? "good" : difficulty >= 4 ? "warning" : "neutral")

/** One match's difficulty for the side playing it, against every position at once. */
export const strength = (difficulty: number): ReadonlyArray<GridStrength> =>
  difficulty <= 0 ? [] : [Shapes.gridStrength({ rank: difficulty, scale: SCALE, detail: `FDR ${difficulty}`, tone: tone(difficulty) })]

/** `row` with each of its games rated as FPL rates it for this club, its doubles each rated apart. */
const rated = (row: GridRow, found: ReadonlyArray<readonly [number, Fpl.Fixture]>): GridRow => {
  const ratings = new Map<number, Array<number>>()
  const add = (at: number, rating: number) => ratings.set(at, [...(ratings.get(at) ?? []), rating])
  for (const [at, f] of found) {
    if (f.home.toUpperCase() === row.club) add(at, f.homeDifficulty)
    else if (f.away.toUpperCase() === row.club) add(at, f.awayDifficulty)
  }
  const rate = (at: number, n: number, game: GridGame): GridGame => ({ ...game, strength: [...strength(ratings.get(at)?.[n] ?? 0)] })
  return { ...row, games: row.games.map((period, at) => period.map((game, n) => rate(at, n, game))) }
}

/**
 * `gameweeks` as a grid: every club in `clubs` a row, its matches each
 * gameweek at FPL's difficulty for its side, the players of yours (and your
 * opponent's) on it, and its difficulty, blanks and doubles.
 */
export const ticker = (
  gameweeks: ReadonlyArray<Fpl.Gameweek>,
  fixtures: Iterable<Fpl.Fixture>,
  clubs: Iterable<string>,
  squads: readonly [ReadonlyArray<Fpl.Player>, ReadonlyArray<Fpl.Player>] = [[], []],
): ScheduleGrid => {
  const periods = gameweeks.map((g) => Shapes.gridPeriod({ key: String(g.id), label: `GW${g.id}`, title: g.name }))
  const at = new Map(gameweeks.map((g, i) => [g.id, i]))
  const found = [...fixtures].flatMap((f) => {
    const i = f.event === null ? undefined : at.get(f.event)
    return i === undefined ? [] : [[i, f] as const]
  })
  const rows = Grid.rows(
    periods,
    found.map(([i, f]) => [i, f.home, f.away] as const),
    () => [],
    Grid.held(squads[0].map((p) => p.team), squads[1].map((p) => p.team)),
    clubs,
  ).map((row) => rated(row, found))
  return Shapes.scheduleGrid({
    period: "gameweek",
    periods,
    rows: [
      ...Grid.withFigures(rows, [
        [Grid.DIFFICULTY.label, Grid.difficulty],
        [Grid.BLANKS.label, Grid.blanks],
        [Grid.DOUBLES.label, Grid.doubles],
      ]),
    ],
    figures: [Grid.DIFFICULTY, Grid.BLANKS, Grid.DOUBLES],
    numbered: true,
    idle: "blank",
  })
}
