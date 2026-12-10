import { InvalidRequestError, Make, Order, type PlayerCard, type PlayerPage, Py } from "@fo/domain"
import { Effect } from "effect"

/**
 * Turning a ranked list of players into one window onto it
 * (`competitions/paging.py`): keep the rows asked for, order them by the
 * column clicked, hand back one page. The sport's own ranking is the default.
 */

const plays = (position: string, wanted: string, filters: ReadonlyMap<string, ReadonlySet<string>>): boolean => {
  const kept = filters.get(wanted)
  if (kept === undefined) return position === wanted
  return position.split(",").some((p) => kept.has(p.trim()))
}

const matches = (card: PlayerCard, query: Order.PlayerQuery, filters: ReadonlyMap<string, ReadonlySet<string>>): boolean => {
  if (query.ids.length > 0 && !query.ids.includes(card.player_id)) return false
  if (query.pickup !== null && card.pickup !== query.pickup) return false
  if (query.position && !plays(card.columns[Make.POSITION_COLUMN] ?? "", query.position, filters)) return false
  if (query.club && Py.casefold(card.club) !== Py.casefold(query.club)) return false
  if (!query.search) return true
  // Across every column: a search is as often for a club or a status as for a person.
  return Py.casefold(Object.values(card.columns).join(" ")).includes(Py.casefold(query.search))
}

/**
 * Filter, order and window a list the sport has already ranked. `filters`
 * are the positions a sport offers, each with the eligibilities it keeps;
 * without them, every position in the pool is offered.
 */
export const page = (
  ranked: ReadonlyArray<PlayerCard>,
  query: Order.PlayerQuery,
  filters?: ReadonlyMap<string, ReadonlySet<string>>,
): PlayerPage => {
  const positions =
    filters !== undefined
      ? [...filters.keys()]
      : Py.sorted(new Set(ranked.map((p) => p.columns[Make.POSITION_COLUMN] ?? "").filter((p) => p !== "")), (p) => p)
  const matched = ranked.filter((card) => matches(card, query, filters ?? new Map()))
  const window = Order.ordered(query, matched).slice(query.offset, query.offset + query.limit)
  return Make.playerPage({ players: [...window], total: matched.length, offset: query.offset, limit: query.limit, positions })
}

/**
 * Which of the `offered` lists `query` asks for, as offered; empty for the
 * whole pool. One nobody offers is refused rather than ignored.
 */
export const view = (query: Order.PlayerQuery, offered: ReadonlyArray<string>): Effect.Effect<string, InvalidRequestError> => {
  if (!query.view) return Effect.succeed("")
  const wanted = Py.casefold(query.view)
  const found = offered.find((name) => Py.casefold(name) === wanted)
  if (found !== undefined) return Effect.succeed(found)
  const choices = offered.length > 0 ? `one of ${offered.join(", ")}` : "none here"
  return Effect.fail(new InvalidRequestError({ detail: `No player list called ${pyRepr(query.view)}: ${choices}.` }))
}

/** `repr` of a string, as Python quotes one in a message. */
const pyRepr = (text: string): string => (text.includes("'") && !text.includes('"') ? `"${text}"` : `'${text.replaceAll("\\", "\\\\").replaceAll("'", "\\'")}'`)
