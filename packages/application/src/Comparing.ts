import {
  type Better,
  Details,
  InvalidRequestError,
  type PlayerComparison,
  type PlayerDetail,
  type StatRow,
  type StatTable,
} from "@fo/domain"
import { Effect } from "effect"

/**
 * Players side by side, from what each one's drawer already shows
 * (`application/comparing.py`): the figures in each drawer's first tab and
 * this season out of its by-season table, laid on one grid per heading. A
 * figure only some have reads as absent for the rest, and the best of a
 * measure that says which way it improves is marked.
 */

/** How many players a comparison holds: `MAX_COMPARED`. */
export const MAX_COMPARED = 4

/** A cell for a measure a player has no figure for. */
export const ABSENT = "—"

const NUMBER = /-?\d+(?:\.\d+)?/
const RECENT = /^(?<measure>.+), (?<window>last (?:game|\d+(?: games)?))$/

/** A value as shown, and which way it improves. */
type Figure = readonly [string, Better | null]

/** The figure a cell leads with ('82%' is 82, '£14.0m' is 14), or none for prose. */
const numberOf = (value: string): number | null => {
  const found = NUMBER.exec(value.replaceAll(",", ""))
  return found === null ? null : Number(found[0])
}

/** Indexes of the best figures; none where fewer than two compare, or all of them tie. */
export const best = (values: ReadonlyArray<string>, better: Better | null): ReadonlyArray<number> => {
  if (better === null) return []
  const numbers = values.flatMap((value, i) => {
    const n = numberOf(value)
    return n === null ? [] : [[i, n] as const]
  })
  if (numbers.length < 2 || new Set(numbers.map(([, n]) => n)).size === 1) return []
  const top = better === "higher" ? Math.max(...numbers.map(([, n]) => n)) : Math.min(...numbers.map(([, n]) => n))
  return numbers.filter(([, n]) => n === top).map(([i]) => i)
}

const row = (label: string, cells: ReadonlyArray<Figure | undefined>): StatRow => {
  const better = cells.find((figure) => figure !== undefined && figure[1] !== null)?.[1] ?? null
  const values = cells.map((figure) => (figure === undefined ? ABSENT : figure[0]))
  return Details.statRow({ label, values, better, best: [...best(values, better)] })
}

/** A measure over his latest games on one row whatever their number, the number moved into the value. */
export const recent = (label: string, value: string): readonly [string, string] => {
  const found = RECENT.exec(label)
  return found?.groups === undefined ? [label, value] : [`${found.groups["measure"]}, recent`, `${value} (${found.groups["window"]})`]
}

/** One player's comparable figures, by heading and then measure: his first tab's groups, and this season. */
const figures = (detail: PlayerDetail): Map<string, Map<string, Figure>> => {
  const first = detail.tabs[0] ?? ""
  const found = new Map<string, Map<string, Figure>>()
  const at = (heading: string) => {
    const section = found.get(heading) ?? new Map<string, Figure>()
    found.set(heading, section)
    return section
  }
  for (const group of detail.groups) {
    if ((group.tab || first) !== first) continue
    for (const stat of group.stats) {
      if (stat.url) continue
      const [label, value] = recent(stat.label, stat.value)
      at(group.title).set(label, [value, stat.better])
    }
  }
  for (const table of detail.tables) {
    if (!table.title.toLowerCase().startsWith("by season") || table.columns.length === 0) continue
    for (const line of table.rows) {
      const [current] = line.values
      if (current !== undefined) at(`${table.columns[0]} season`).set(line.label, [current, line.better])
    }
  }
  return found
}

/**
 * `details` on one grid per heading: a row per measure any of them has, a
 * column per player, in the order given. Refused for more than
 * `MAX_COMPARED` players, or none.
 */
export const comparison = (details: ReadonlyArray<PlayerDetail>): Effect.Effect<PlayerComparison, InvalidRequestError> => {
  if (details.length < 1 || details.length > MAX_COMPARED) {
    return Effect.fail(new InvalidRequestError({ detail: `Compare 1 to ${MAX_COMPARED} players.` }))
  }
  const lines = details.map(figures)
  const headings = [...new Set(lines.flatMap((line) => [...line.keys()]))]
  const names = details.map((detail) => detail.name)
  const tables = headings.map((heading): StatTable => {
    const sections = lines.map((line) => line.get(heading) ?? new Map<string, Figure>())
    const measures = [...new Set(sections.flatMap((section) => [...section.keys()]))]
    return Details.statTable({
      title: heading,
      columns: names,
      rows: measures.map((label) => row(label, sections.map((section) => section.get(label)))),
      absent: ABSENT,
    })
  })
  return Effect.succeed(
    Details.playerComparison({ players: details.map((detail) => ({ ...detail, groups: [], tables: [], tabs: [] })), tables }),
  )
}
