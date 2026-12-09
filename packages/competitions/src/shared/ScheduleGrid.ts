import { type GridGame, type GridPeriod, type GridRow, type GridStrength, Py, Shapes } from "@fo/domain"

/**
 * The schedule grid's policy, whatever the sport (`competitions/schedule_grid.py`):
 * rows of clubs from the period's games, and what each row counts. The parts
 * a competition answered here reads so far: difficulty, blanks and doubles.
 */

/** One real game: the index of its period, then the home club and the away club. */
export type Fixture = readonly [at: number, home: string, away: string]

/** How hard each club is to face, by the club. */
export type Strengths = (club: string) => ReadonlyArray<GridStrength>

export const DIFFICULTY = Shapes.gridFigure({
  label: "Σ",
  hint: "Difficulty summed over the periods shown; lower is easier",
  lower_is_better: true,
})
export const BLANKS = Shapes.gridFigure({ label: "Blank", hint: "Periods without a game", lower_is_better: true })
export const DOUBLES = Shapes.gridFigure({ label: "×2", hint: "Periods with two games" })

const count = (values: Iterable<string>) => {
  const found = new Map<string, number>()
  for (const value of values) found.set(value, (found.get(value) ?? 0) + 1)
  return found
}

/** Each club's rostered players, yours then theirs, upper-cased as `rows` keys its clubs. */
export const held = (mine: Iterable<string>, theirs: Iterable<string> = []): ReadonlyMap<string, readonly [number, number]> => {
  const yours = count([...mine].map((club) => club.toUpperCase()))
  const others = count([...theirs].map((club) => club.toUpperCase()))
  return new Map([...new Set([...yours.keys(), ...others.keys()])].map((club) => [club, [yours.get(club) ?? 0, others.get(club) ?? 0] as const]))
}

/**
 * A row per club with a game among `fixtures` (and per club in `clubs`,
 * playing or not), alphabetical, with its games in each period and the
 * rostered players each side has on it.
 */
export const rows = (
  periods: ReadonlyArray<GridPeriod>,
  fixtures: Iterable<Fixture>,
  strength: Strengths,
  holding: ReadonlyMap<string, readonly [number, number]> = new Map(),
  clubs: Iterable<string> = [],
): ReadonlyArray<GridRow> => {
  const games = new Map<string, Array<Array<GridGame>>>()
  const of = (club: string) => {
    const found = games.get(club) ?? periods.map(() => [])
    games.set(club, found)
    return found
  }
  for (const club of clubs) of(club.toUpperCase())
  for (const [at, home, away] of fixtures) {
    if (at < 0 || at >= periods.length) continue
    const [h, a] = [home.toUpperCase(), away.toUpperCase()]
    of(h)[at]!.push(Shapes.gridGame({ opponent: a, home: true, strength: [...strength(a)] }))
    of(a)[at]!.push(Shapes.gridGame({ opponent: h, home: false, strength: [...strength(h)] }))
  }
  return Py.sorted([...games], ([club]) => club).map(([club, found]) =>
    Shapes.gridRow({ club, yours: holding.get(club)?.[0] ?? 0, theirs: holding.get(club)?.[1] ?? 0, games: found }),
  )
}

const overall = (game: GridGame) => game.strength.find((s) => !s.position)?.rank

/** A row's difficulty summed over every game it plays. */
export const difficulty = (row: GridRow): number => row.games.flat().reduce((total, game) => total + (overall(game) ?? 0), 0)

/** A row's periods without a game. */
export const blanks = (row: GridRow): number => row.games.filter((games) => games.length === 0).length

/** A row's periods with two games or more. */
export const doubles = (row: GridRow): number => row.games.filter((games) => games.length > 1).length

/** `found`, each row carrying its value for each of `figures`, by label. */
export const withFigures = (
  found: ReadonlyArray<GridRow>,
  figures: ReadonlyArray<readonly [string, (row: GridRow) => number]>,
): ReadonlyArray<GridRow> =>
  found.map((row) => ({ ...row, figures: Object.fromEntries(figures.map(([label, figure]) => [label, figure(row)])) }))
