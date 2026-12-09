import { Py } from "@fo/domain"
import type { Fpl } from "@fo/platforms"
import { ordinal } from "../shared/Places"

/** The league beyond the gameweek: which mini-league an id names, and how a place in it reads (`premier_league/league.py`). */

/**
 * The mini-league behind an id, or null where it names none of this entry's:
 * the overall standing a manager with no private league is offered is no
 * league with a table.
 */
export const leagueOf = (entry: Fpl.Entry, leagueId: string): Fpl.MiniLeague | null =>
  entry.leagues.find((league) => String(league.id) === leagueId) ?? null

/** A mini-league position in its own format's terms: '3 of 12', '1st · head-to-head'. */
export const standing = (league: Fpl.MiniLeague): string => {
  if (league.isH2h) return `${ordinal(league.rank)} · head-to-head`
  if (league.rankCount) return `${Py.grouped(league.rank)} of ${Py.grouped(league.rankCount)}`
  return Py.grouped(league.rank)
}

/** FPL's own 1-5 scale: 4 is where its UI starts calling a run hard. */
export const HARD_FIXTURE = 4
