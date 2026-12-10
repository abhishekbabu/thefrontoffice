import { type Failure, Played } from "@fo/domain"
import { Fpl, FplClient } from "@fo/platforms"
import { Effect } from "effect"
import { armband, period, type Placed } from "../shared/Bench"
import { bestLineup } from "./Rules"

/**
 * The gameweeks finished, as a mini-league holds them (`premier_league/results.py`):
 * what luck is read from. A head-to-head league's ties carry both scores net of
 * hits; a classic league's are each manager's history net of hits, read for
 * all-play alone. Your eleven each gameweek, after automatic substitutions, is
 * set against the best legal eleven of the same fifteen, and the armband
 * against the best eleven's best scorer.
 */

/** The chip that scores all fifteen: a gameweek played under it left nobody on the bench. */
export const BENCH_BOOST = "bboost"

/** Who wore the armband as the game scored it, and how many times over beyond once his points counted. */
export const worn = (squad: Fpl.Squad, live: ReadonlyMap<number, Fpl.LiveStat>): readonly [number | null, number] => {
  const captain = squad.picks.find((p) => p.isCaptain)
  const vice = squad.picks.find((p) => p.isViceCaptain)
  const extra = captain !== undefined ? Math.max(1, captain.multiplier - 1) : 1
  const stat = captain !== undefined ? live.get(captain.element) : undefined
  const played = stat !== undefined && Fpl.hasPlayed(stat)
  const wearer = played || vice === undefined ? captain : vice
  return [wearer?.element ?? null, extra]
}

/** One gameweek's eleven as it played, after automatic substitutions, against the best legal one. */
export const eleven = (
  gw: number,
  squad: Fpl.Squad,
  catalog: ReadonlyMap<number, Fpl.Player>,
  live: ReadonlyMap<number, Fpl.LiveStat>,
): Played.LineupPeriod => {
  const cameOn = new Set(squad.automaticSubs.map(([element]) => element))
  const wentOff = new Set(squad.automaticSubs.map(([, element]) => element))
  const fifteen = squad.picks.flatMap((p) => {
    const found = catalog.get(p.element)
    return found === undefined ? [] : [found]
  })
  const starting =
    squad.activeChip === BENCH_BOOST
      ? new Set(squad.picks.map((p) => p.element))
      : new Set([...squad.picks.filter((p) => Fpl.isStarting(p) && !wentOff.has(p.element)).map((p) => p.element), ...cameOn])
  const scored = (player: Fpl.Player) => live.get(player.id)?.points ?? 0
  const best = bestLineup(fifteen, scored)
  const placed = new Map<number, Placed>(
    fifteen.map((p) => [p.id, { player_id: String(p.id), name: p.name, value: scored(p), started: starting.has(p.id) }] as const),
  )
  const found = period(gw, [...placed.values()], new Set(best.starters.map((p) => String(p.id))))
  const [wearer, extra] = worn(squad, live)
  return armband(found, wearer !== null ? placed.get(wearer) : undefined, best.captain !== null ? placed.get(best.captain.id) : undefined, extra)
}

/** Your eleven in each gameweek finished against the best one; none where any would not load. */
const lineups = (entryId: number, finished: ReadonlyArray<number>) =>
  Effect.gen(function* () {
    if (finished.length === 0) return []
    const client = yield* FplClient
    const loaded = yield* Effect.result(
      Effect.all([client.players, client.results(finished), Effect.forEach(finished, (gw) => client.squad(entryId, gw))]),
    )
    if (loaded._tag === "Failure") {
      yield* Effect.logWarning(`Reading the season without your elevens, they would not load: ${loaded.failure.detail}`)
      return null
    }
    const [catalog, live, squads] = loaded.success
    return finished.map((gw, i) => eleven(gw, squads[i]!, catalog, live.get(gw) ?? new Map()))
  })

/** Every gameweek finished, each manager's points in it, and your eleven in each against the best one. */
export const seasonResults = Effect.fn("PremierLeague.seasonResults")(function* (entryId: number, league: Fpl.MiniLeague) {
  const client = yield* FplClient
  const rows = yield* client.standings(league.id, league.isH2h)
  const finished = (yield* client.gameweeks).filter((g) => g.finished).map((g) => g.id)
  const names = new Map(rows.map((row) => [String(row.entry), row.entryName] as const))
  const scores = new Map<number, Array<Played.TeamScore>>()
  if (league.isH2h) {
    const seasons: Array<readonly [number, ReadonlyMap<number, Fpl.H2HMatch>]> = []
    for (const row of rows) seasons.push([row.entry, yield* client.h2hSeason(league.id, row.entry)])
    for (const gw of finished) {
      scores.set(
        gw,
        seasons.flatMap(([entry, ties]) => {
          const tie = ties.get(gw)
          return tie === undefined ? [] : [Played.teamScore({ team_id: String(entry), opponent: String(tie.opponentEntry), points: tie.myPoints })]
        }),
      )
    }
  } else {
    const nets: Array<readonly [number, ReadonlyMap<number, number>]> = []
    for (const row of rows) {
      const history = yield* client.history(row.entry)
      nets.push([row.entry, new Map(history.map((r) => [r.event, r.points - r.transfersCost] as const))])
    }
    for (const gw of finished) {
      scores.set(
        gw,
        nets.flatMap(([entry, net]) => (net.has(gw) ? [Played.teamScore({ team_id: String(entry), points: net.get(gw)! })] : [])),
      )
    }
  }
  return {
    mine: String(entryId),
    names,
    weeks: [...scores].filter(([, found]) => found.length > 0).map(([week, found]) => ({ week, scores: found, best: null, healthy: null })),
    categories: [],
    lineups: yield* lineups(entryId, finished),
    unit: "pts",
    median: false,
    missed: null,
  } satisfies Played.SeasonResults as Played.SeasonResults
}) satisfies (...args: never) => Effect.Effect<Played.SeasonResults, Failure, FplClient>
