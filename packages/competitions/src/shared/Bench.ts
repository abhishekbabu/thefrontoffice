import { type BenchedStart, type Played, Py } from "@fo/domain"

/**
 * One lineup set against the best one from the same players
 * (`competitions/bench.py`): what it scored, what the best would have, and
 * who sat. Each competition finds its best lineup by its own slot rules and
 * hands the result here, so what counts as left on the bench is decided once.
 */

/** One player in a lineup period: what he added started, and whether you started him. */
export interface Placed {
  readonly player_id: string
  readonly name: string
  readonly value: number
  readonly started: boolean
}

const benchedStart = (fields: Pick<BenchedStart, "week" | "player_id" | "player" | "lost"> & Partial<BenchedStart>): BenchedStart => ({
  times: 1,
  day: null,
  armband: false,
  inferred: false,
  ...fields,
})

/**
 * Your lineup of `players` against the best one, `best` its players' ids:
 * each the best starts and yours did not set against one of yours it leaves
 * out, the most valuable against the least, an empty slot counting nought.
 */
export const period = (
  week: number,
  players: ReadonlyArray<Placed>,
  best: ReadonlySet<string>,
  day: string | null = null,
  inferred = false,
): Played.LineupPeriod => {
  const scored = Py.sum(players.filter((p) => p.started).map((p) => p.value))
  const top = Math.max(Py.sum(players.filter((p) => best.has(p.player_id)).map((p) => p.value)), scored)
  const sat = Py.sorted(
    players.filter((p) => best.has(p.player_id) && !p.started),
    (p) => -p.value,
  )
  const out = players
    .filter((p) => p.started && !best.has(p.player_id))
    .map((p) => p.value)
    .sort((a, b) => a - b)
  const rows = sat.flatMap((p, n) => {
    const gain = p.value - (out[n] ?? 0)
    return gain > 0 ? [benchedStart({ week, player_id: p.player_id, player: p.name, lost: Py.round(gain, 2), day, inferred })] : []
  })
  return { week, scored: Py.round(scored, 2), best: Py.round(top, 2), benched: top > scored ? rows : [], inferred }
}

/** `found` with a captaincy counted: `extra` more of the wearer's score, yours against the best one's. */
export const armband = (found: Played.LineupPeriod, worn: Placed | undefined, best: Placed | undefined, extra: number): Played.LineupPeriod => {
  const mine = extra * (worn?.value ?? 0)
  const top = extra * (best?.value ?? 0)
  const scored = found.scored + mine
  const row =
    best !== undefined && top > mine && (worn === undefined || best.player_id !== worn.player_id)
      ? [benchedStart({ week: found.week, player_id: best.player_id, player: best.name, lost: Py.round(top - mine, 2), armband: true })]
      : []
  return { ...found, scored: Py.round(scored, 2), best: Py.round(Math.max(found.best + top, scored), 2), benched: [...found.benched, ...row] }
}
