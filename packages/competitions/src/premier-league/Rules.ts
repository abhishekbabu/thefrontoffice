import { Py } from "@fo/domain"
import { Fpl } from "@fo/platforms"

/**
 * The rules of the game the reads here need: who plays, what a pick scores,
 * the squads (`premier_league/rules.py`). Everything else in the competition
 * asks here rather than restating a rule, so the market, the lineups and the
 * live score cannot disagree about one. Picking an eleven and pricing a
 * transfer are the to-do list's, which stays with the Python app for now.
 */

/** Injured, suspended, unavailable, not in the squad. Doubtful is not among them. */
export const RULED_OUT: ReadonlySet<string> = new Set(["i", "s", "u", "n"])

/** The chance of playing, in percent, below which a player is not counted on to start. */
export const LIKELY_TO_PLAY = 75

/** Chips whose week's transfers are free and leave the banked allowance where it was. */
export const TRANSFER_CHIPS: ReadonlySet<string> = new Set(["wildcard", "freehit"])

// What a match scores, by position, under the 2025/26 rules.
export const APPEARANCE_POINTS = 2
export const GOAL_POINTS: Readonly<Record<string, number>> = { GKP: 10, DEF: 6, MID: 5, FWD: 4 }
export const ASSIST_POINTS = 3
export const CLEAN_SHEET_POINTS: Readonly<Record<string, number>> = { GKP: 4, DEF: 4, MID: 1, FWD: 0 }
export const SAVES_PER_POINT = 3

/**
 * Defensive contribution a match must reach for its two points, by position:
 * clearances, blocks, interceptions and tackles, recoveries too further
 * forward. A keeper earns none.
 */
export const DEFENSIVE_THRESHOLDS: Readonly<Record<string, number>> = { DEF: 10, MID: 12, FWD: 12 }

/** What a player is worth to a decision, in expected points (`Worth.Valuation`). */
export type Value = (player: Fpl.Player) => number

/** Whether the game expects this player to be able to feature: no ruled-out status, no published nought. */
export const plays = (player: Fpl.Player): boolean => player.chanceOfPlaying !== 0 && !RULED_OUT.has(player.status)

/** Whether he can be counted on to start: he plays, and no doubt below `LIKELY_TO_PLAY`. */
export const likely = (player: Fpl.Player): boolean =>
  plays(player) && (player.chanceOfPlaying === null || player.chanceOfPlaying >= LIKELY_TO_PLAY)

/** Free transfers bank up to five. */
export const MAX_FREE_TRANSFERS = 5

/** Points deducted per transfer beyond the free allowance. */
export const TRANSFER_HIT = 4

/**
 * How many free transfers are available going into gameweek `upcoming`,
 * from the public history: one earned by the first gameweek, one more each
 * gameweek after its own transfers are spent (never below nought, at most
 * five), a Wildcard or Free Hit week leaving the bank as it was. One where
 * there is no history, which is never wrong in the manager's favour.
 */
export const freeTransfers = (
  history: ReadonlyArray<Fpl.GameweekResult>,
  upcoming: number,
  chips: Iterable<Fpl.ChipPlay>,
): number => {
  const chipWeeks = new Set([...chips].filter((chip) => TRANSFER_CHIPS.has(chip.name)).map((chip) => chip.event))
  const played = Py.sorted(
    history.filter((row) => row.event < upcoming),
    (row) => row.event,
  )
  if (played.length === 0) return 1
  let available = 1
  for (const row of played.slice(1)) {
    if (chipWeeks.has(row.event)) continue
    available = Math.min(MAX_FREE_TRANSFERS, Math.max(0, available - row.transfersMade) + 1)
  }
  return available
}

/** The chips that can still be played on gameweek `week`: issued for a window covering it, not yet spent in it. */
export const chipsLeft = (issued: ReadonlyArray<Fpl.Chip>, played: ReadonlyArray<Fpl.ChipPlay>, week: number): ReadonlyArray<Fpl.Chip> =>
  issued.filter((c) => Fpl.covers(c, week) && !played.some((p) => Fpl.covers(c, p.event) && p.name === c.name))

/** The Wildcard or Free Hit played on gameweek `week`, whose transfers are all free; none where neither is. */
export const chipInPlay = (played: ReadonlyArray<Fpl.ChipPlay>, week: number): Fpl.ChipPlay | undefined =>
  played.find((p) => p.event === week && TRANSFER_CHIPS.has(p.name))

/** A manager's fifteen for one gameweek, each player beside the pick that placed them, in pick order. */
export interface Roster {
  readonly squad: Fpl.Squad
  readonly picked: ReadonlyArray<readonly [Fpl.Pick, Fpl.Player]>
}

export const players = (roster: Roster): ReadonlyArray<Fpl.Player> => roster.picked.map(([, player]) => player)

export const starters = (roster: Roster): ReadonlyArray<Fpl.Player> =>
  roster.picked.filter(([pick]) => Fpl.isStarting(pick)).map(([, player]) => player)

export const captain = (roster: Roster): Fpl.Player | null => roster.picked.find(([pick]) => pick.isCaptain)?.[1] ?? null

/**
 * What the gameweek has scored so far, or null before anyone counted has
 * played: each player by his pick's multiplier, the game's own statement of
 * the week's chips.
 */
export const scored = (roster: Roster, live: ReadonlyMap<number, Fpl.LiveStat>): number | null => {
  const counted = roster.picked.flatMap(([pick, player]) => {
    const stat = live.get(player.id)
    return pick.multiplier && stat !== undefined ? [[pick, stat] as const] : []
  })
  if (!counted.some(([, stat]) => Fpl.hasPlayed(stat))) return null
  return counted.reduce((total, [pick, stat]) => total + stat.points * pick.multiplier, 0)
}

/** The picks joined to the players they name, in the order the manager set them. */
export const roster = (squad: Fpl.Squad, catalog: ReadonlyMap<number, Fpl.Player>): Roster => ({
  squad,
  picked: Py.sorted(
    squad.picks.flatMap((pick) => {
      const player = catalog.get(pick.element)
      return player === undefined ? [] : [[pick, player] as const]
    }),
    ([pick]) => pick.position,
  ),
})

/** What one row scored as the manager sees it: multiplied for an armband, raw on the bench. */
export const pointsOf = (pick: Fpl.Pick, stat: Fpl.LiveStat): number => stat.points * Math.max(pick.multiplier, 1)

/** What one row was projected for the gameweek being played, multiplied as `pointsOf` multiplies. */
export const projectedOf = (pick: Fpl.Pick, player: Fpl.Player): number => player.expectedThis * Math.max(pick.multiplier, 1)

/** Each club's matches in a gameweek, by club, in the clubs' order: none is a blank, two a double. */
export const fixturesByClub = (
  fixtures: ReadonlyArray<Fpl.Fixture>,
  clubs: Iterable<string>,
): ReadonlyMap<string, ReadonlyArray<Fpl.Opponent>> =>
  new Map(
    Py.sorted(new Set(clubs), (club) => club).map((club) => [
      club,
      fixtures.flatMap((fixture) => {
        const opponent = Fpl.opponentOf(fixture, club)
        return opponent === null ? [] : [opponent]
      }),
    ]),
  )
