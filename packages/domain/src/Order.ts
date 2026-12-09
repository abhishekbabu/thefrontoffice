import { type Key, sorted, casefold } from "./Py"
import type { PlayerCard } from "./models/Players"
import type { Pickup } from "./models/Players"

/** Rows a page of a player list holds unless the caller asks for another number. */
export const PAGE_SIZE = 50

/** The most rows one page may hold. */
export const MAX_PAGE = 200

/**
 * Which column a player list is ordered by, and which way: `PlayerOrder`.
 * Empty sorts by the competition's own ranking.
 */
export interface PlayerOrder {
  readonly sort: string
  readonly descending: boolean
}

/** How much of a player list to return, in what order, and which of it: `PlayerQuery`. */
export interface PlayerQuery extends PlayerOrder {
  readonly offset: number
  readonly limit: number
  readonly position: string
  readonly club: string
  readonly search: string
  readonly view: string
  readonly pickup: Pickup | null
  readonly ids: ReadonlyArray<string>
}

/** An order as a request leaves it: anything unsaid at its default. */
export const playerOrder = (fields: Partial<PlayerOrder> = {}): PlayerOrder => ({
  sort: fields.sort ?? "",
  descending: fields.descending ?? true,
})

/** A query as a request leaves it: anything unsaid at its default. */
export const playerQuery = (fields: Partial<PlayerQuery> = {}): PlayerQuery => ({
  ...playerOrder(fields),
  offset: fields.offset ?? 0,
  limit: fields.limit ?? PAGE_SIZE,
  position: fields.position ?? "",
  club: fields.club ?? "",
  search: fields.search ?? "",
  view: fields.view ?? "",
  pickup: fields.pickup ?? null,
  ids: fields.ids ?? [],
})

/**
 * `cards` in `order`, or as they came where no column is named: the number
 * behind a formatted column where a card has one, and rows with nothing in
 * the column last in both directions.
 */
export const ordered = (order: PlayerOrder, cards: ReadonlyArray<PlayerCard>): ReadonlyArray<PlayerCard> => {
  const column = order.sort
  if (!column) return cards
  const numeric = cards.some((card) => column in card.values)
  const has = (card: PlayerCard) => (numeric ? column in card.values : Boolean(card.columns[column]))
  const key = (card: PlayerCard): Key => (numeric ? (card.values[column] ?? 0) : casefold(card.columns[column] ?? ""))
  return [...sorted(cards.filter(has), key, order.descending), ...cards.filter((card) => !has(card))]
}
