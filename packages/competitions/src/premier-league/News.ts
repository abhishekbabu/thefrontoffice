import { type ExpectedReturn, Make, Py, type StatGroup } from "@fo/domain"
import { Fpl } from "@fo/platforms"
import * as Dates from "../shared/Dates"
import { approximately, injuryStats } from "../shared/Injuries"

/**
 * FPL's one line of news on a player (`premier_league/news.py`): a status, a
 * chance of playing and a sentence, "Knee injury - Expected back 28 Nov". The
 * sentence is the only place it says when he is back, without a year, so the
 * year is the first that puts the day on or after the news itself.
 */

const RETURN = /\b(?:expected back|until)\s+(\d{1,2})\s+([A-Za-z]{3})/i

const SEPARATOR = " - "

/** Whose word a return is: the game's own. */
export const SOURCE = "FPL"

/** One player's news, read: what is wrong, the club's word on it, and the day he is due back. */
export interface News {
  readonly what: string
  readonly word: string
  readonly returns: Dates.Day | null
}

const returnDay = (text: string, player: Fpl.Player): Dates.Day | null => {
  const found = RETURN.exec(text)
  if (found === null || player.newsAdded === null) return null
  const index = Dates.MONTHS.findIndex((name) => Py.casefold(name) === Py.casefold(found[2] ?? ""))
  if (index < 0) return null
  const said = Dates.utcDay(player.newsAdded)
  const day = Dates.day(said.year, index + 1, Number(found[1]))
  if (day === null) return null
  return Dates.onOrAfter(day, said) ? day : Dates.day(said.year + 1, index + 1, day.day)
}

/** His news line in its parts; the day back where FPL gives one. */
export const read = (player: Fpl.Player): News => {
  const text = player.news.trim()
  const at = text.indexOf(SEPARATOR)
  const [what, word] = at >= 0 ? [text.slice(0, at), text.slice(at + SEPARATOR.length)] : ["", text]
  return { what: what.trim(), word: word.trim(), returns: returnDay(text, player) }
}

/** When FPL expects him back, for a player it has flagged; null for one fit. Firm only where the line names a day. */
export const expectedReturn = (player: Fpl.Player): ExpectedReturn | null => {
  const status = Fpl.availability(player)
  if (!status) return null
  const news = read(player)
  return Make.expectedReturn({
    day: news.returns === null ? null : Dates.iso(news.returns),
    firm: news.returns !== null,
    source: SOURCE,
    status,
    word: player.news.trim(),
    as_of: player.newsAdded === null ? null : Dates.iso(Dates.utcDay(player.newsAdded)),
  })
}

/** The group's heading by status; anything else is about whether he is there at all. */
export const TITLES: Readonly<Record<string, string>> = { i: "Injury", d: "Injury", s: "Suspension" }

/** How a return day reads: '~28 Nov · GW13', with the first gameweek whose deadline is on or after it. */
export const backBy =
  (gameweeks: ReadonlyArray<Fpl.Gameweek>) =>
  (day: Dates.Day): string => {
    const week = Py.sorted(gameweeks, (g) => g.id).find((g) => Dates.onOrAfter(Dates.utcDay(g.deadline), day))
    return week === undefined ? approximately(day) : `${approximately(day)} · GW${week.id}`
  }

/** The drawer's Injury group (or Suspension, or Availability) for a player FPL has flagged; null for one fit. */
export const group = (player: Fpl.Player, gameweeks: ReadonlyArray<Fpl.Gameweek>): StatGroup | null => {
  const status = Fpl.availability(player)
  if (!status) return null
  const news = read(player)
  return Make.statGroup({
    title: TITLES[player.status] ?? "Availability",
    stats: [
      ...injuryStats(status, {
        injury: news.what,
        returns: news.returns,
        comment: news.word,
        updated: player.newsAdded === null ? null : Dates.utcDay(player.newsAdded),
        back: backBy(gameweeks),
      }),
    ],
  })
}
