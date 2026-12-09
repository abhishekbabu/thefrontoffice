import { Make, type PlayerCard, Py, type RoleDependence, type Stat } from "@fo/domain"
import { Fpl } from "@fo/platforms"
import { expectedReturn } from "./News"
import { plays, type Roster, type Value } from "./Rules"

/**
 * How an FPL player reads on a page: a squad or market row
 * (`premier_league/views.py`). Everything here reads the bootstrap catalog
 * every other call already reads, so depth costs nothing.
 */

/** What he adds the gameweek to come: what the market is sorted on. */
export const WORTH_COLUMN = "Worth"

/** The numbers behind the formatted columns, so any of them sorts as a number. */
const marketValues = (player: Fpl.Player, value: Value): Record<string, number> => ({
  Price: player.cost / 10,
  [WORTH_COLUMN]: value(player),
  xPts: player.expectedPoints,
  Form: player.form,
  Points: player.totalPoints,
  xGI: player.expectedGoalInvolvements,
  Owned: player.selectedBy,
})

const marketColumns = (player: Fpl.Player, value: Value): Record<string, string> => ({
  [Make.PLAYER_COLUMN]: player.name,
  [Make.POSITION_COLUMN]: player.position,
  Club: player.team,
  Price: Fpl.asMillions(player.cost),
  [WORTH_COLUMN]: Py.fixed(value(player), 1),
  xPts: Py.fixed(player.expectedPoints, 1),
  Form: Py.fixed(player.form, 1),
  Points: Py.int(player.totalPoints),
  xGI: Py.fixed(player.expectedGoalInvolvements, 2),
  Owned: `${Py.fixed(player.selectedBy, 1)}%`,
  [Make.STATUS_COLUMN]: Fpl.availability(player),
})

/**
 * One table shape for any manager's fifteen, each at his worth for the
 * gameweek to come, and whose absence his points hang on where `roles` reads it.
 */
export const squadCards = (
  squad: Roster,
  value: Value,
  roles: (player: Fpl.Player) => ReadonlyArray<RoleDependence> = () => [],
): ReadonlyArray<PlayerCard> =>
  squad.picked.map(([pick, player]) => {
    const dependences = roles(player)
    const starting = Fpl.isStarting(pick)
    return Make.playerCard({
      player_id: String(player.id),
      club: player.team,
      ruled_out: !plays(player),
      lineup: starting ? "starter" : "bench",
      expected_return: expectedReturn(player),
      dependence: dependences[0] ?? null,
      dependences: [...dependences],
      columns: { ...marketColumns(player, value), [Make.SLOT_COLUMN]: starting ? (pick.isCaptain ? "C" : "XI") : "BN" },
      values: marketValues(player, value),
    })
  })

/**
 * His gameweek as a pick reads it: 'Blank' toned warning, '1 fixture', or
 * 'Double' toned good; then FPL's xP and the app's own worth for it.
 */
export const gameweek = (player: Fpl.Player, matches: number, worth: number): Stat =>
  Make.stat({
    label: matches === 0 ? "Blank" : matches === 1 ? "1 fixture" : matches === 2 ? "Double" : `${matches} fixtures`,
    value: `${Py.fixed(player.expectedPoints, 1)} xP · ${WORTH_COLUMN.toLowerCase()} ${Py.fixed(worth, 1)}`,
    tone: matches === 0 ? "warning" : matches > 1 ? "good" : "neutral",
  })

/** One player on the market; `fixtures` is each club's matches in the gameweek to come, where they loaded. */
export const marketCard = (player: Fpl.Player, value: Value, fixtures?: ReadonlyMap<string, number>): PlayerCard => {
  const matches = fixtures?.get(player.team)
  return Make.playerCard({
    player_id: String(player.id),
    club: player.team,
    ruled_out: !plays(player),
    expected_return: expectedReturn(player),
    this_week: matches === undefined ? null : gameweek(player, matches, value(player)),
    columns: marketColumns(player, value),
    values: marketValues(player, value),
  })
}

/** A club's matches this gameweek as a row reads them: 'vs LIV (2), at MCI (4)'; `nameOf` spells the opponent. */
export const fixtureText = (opponents: ReadonlyArray<Fpl.Opponent>, nameOf: (club: string) => string = (club) => club): string =>
  opponents.length === 0
    ? "no fixture"
    : opponents.map((m) => `${m.home ? "vs" : "at"} ${nameOf(m.club)} (${m.difficulty})`).join(", ")
