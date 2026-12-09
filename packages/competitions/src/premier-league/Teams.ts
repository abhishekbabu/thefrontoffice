import { TeamRef } from "@fo/domain"
import { FplClient } from "@fo/platforms"
import { Effect, Option } from "effect"

/** A manager's points page on FPL's own site: `ENTRY_URL` in `premier_league/fpl.py`. */
const entryUrl = (entryId: number, gameweek: number) =>
  `https://fantasy.premierleague.com/entry/${entryId}/event/${gameweek}`

/**
 * Python orders strings by code point; JavaScript's `<` by UTF-16 unit, which
 * puts an emoji before a CJK character. Compared as Python does, a team name
 * sorts the same on both servers.
 */
const byCodePoint = (a: string, b: string): number => {
  const left = Array.from(a, (char) => char.codePointAt(0)!)
  const right = Array.from(b, (char) => char.codePointAt(0)!)
  for (let i = 0; i < Math.min(left.length, right.length); i++) {
    const gap = left[i]! - right[i]!
    if (gap !== 0) return gap
  }
  return left.length - right.length
}

/**
 * Everyone in the mini-league, yours first: `FPLProvider.teams`. The table is
 * the membership list; a league id that is none of the entry's (the overall
 * standing a manager with no private league is offered) has no teams.
 */
export const teams = Effect.fn("PremierLeague.teams")(function* (entryId: number, leagueId: string) {
  const client = yield* FplClient
  const entry = yield* client.entry(entryId)
  const league = entry.leagues.find((candidate) => String(candidate.id) === leagueId)
  if (league === undefined) return []
  const rows = yield* client.standings(league.id, league.isH2h)
  if (rows.length === 0) return []
  // At the latest gameweek with picks to show, as Python reads it once a row asks.
  const gameweek = Option.match(yield* client.currentGameweek, { onNone: () => 1, onSome: (current) => current.id })
  const refs = rows.map(
    (row) =>
      TeamRef.make({
        team_id: String(row.entry),
        name: row.entryName,
        detail: row.manager,
        url: entryUrl(row.entry, gameweek),
        is_mine: row.entry === entryId,
      }),
  )
  return refs.sort(
    (a, b) => Number(b.is_mine) - Number(a.is_mine) || byCodePoint(a.name.toLowerCase(), b.name.toLowerCase()),
  )
})
