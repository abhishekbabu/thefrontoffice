import {
  type Action,
  Make,
  NotFoundError,
  Py,
  Shapes,
  type Side,
  type Spot,
  type SpotScoring,
  type Stat,
  type Tone,
  type WeekRange,
} from "@fo/domain"
import { Fpl, FplClient, FplError, type FplFailure, Timestamps } from "@fo/platforms"
import { DateTime, Effect, Option } from "effect"
import { atTime } from "../shared/Dates"
import { leagueOf, tieScore } from "./League"
import {
  captain,
  fixturesByClub,
  type Lineup,
  pointsWithCaptain,
  freeTransfers,
  players,
  pointsOf,
  projectedOf,
  type Roster,
  roster,
  scored as scoredOf,
  starters,
  type Value,
} from "./Rules"
import { fixtureText } from "./Views"

/**
 * One FPL gameweek (`premier_league/week.py`): which one, the squads in it,
 * any gameweek browsed, played, under way or to come, and the one in focus
 * with its header, its chips and the to-do list the week engine marks.
 */

/**
 * The latest gameweek whose picks are published: FPL's own `is_current`,
 * which moves only at a deadline. Before the season no squad can be read.
 */
export const picked = Effect.gen(function* () {
  const current = yield* (yield* FplClient).currentGameweek
  if (Option.isNone(current)) return yield* new FplError({ detail: "Season not started; no squad yet." })
  return current.value
})

/**
 * Free transfers going into `upcoming`, from the history and the chips
 * spent. A chip list that will not load leaves the allowance unknowable, so
 * it falls back to the floor of one, never wrong in the manager's favour.
 */
export const allowance = Effect.fn("PremierLeague.allowance")(function* (entryId: number, upcoming: number) {
  const client = yield* FplClient
  const history = yield* client.history(entryId)
  const played = yield* client.chipsPlayed(entryId).pipe(
    Effect.map(Option.some),
    Effect.catch((error) => Effect.as(Effect.logWarning(`Counting one free transfer without the chips played: ${error.detail}`), Option.none())),
  )
  return Option.match(played, { onNone: () => 1, onSome: (chips) => freeTransfers(history, upcoming, chips) })
})

/** A manager's fifteen as they set them for `gameweek`. */
export const squadOf = Effect.fn("PremierLeague.squadOf")(function* (entryId: number, gameweek: number) {
  const client = yield* FplClient
  return roster(yield* client.squad(entryId, gameweek), yield* client.players)
})

// ── which gameweek ────────────────────────────────────────────────────

/** Whether every match of `gameweek` has been played, whether or not FPL has closed it yet. */
export const over = Effect.fn("PremierLeague.over")(function* (gameweek: Fpl.Gameweek) {
  if (gameweek.finished) return true
  const fixtures = yield* (yield* FplClient).fixtures(gameweek.id)
  return fixtures.length > 0 && fixtures.every((f) => f.finished)
})

/**
 * The gameweek the week view is about: the one being played, or once it is
 * over, the next. Before the season the first gameweek is next; after it,
 * the last stays.
 */
export const focus = Effect.gen(function* () {
  const client = yield* FplClient
  const current = yield* client.currentGameweek
  if (Option.isNone(current)) return yield* client.upcomingGameweek
  if (!(yield* over(current.value))) return current.value
  const upcoming = yield* client.upcomingGameweek
  return upcoming.id > current.value.id ? upcoming : current.value
})

/** The season's gameweek `week`; not found where the season has none. */
export const numbered = Effect.fn("PremierLeague.numbered")(function* (week: number) {
  const found = (yield* (yield* FplClient).gameweeks).find((g) => g.id === week)
  if (found === undefined) return yield* new NotFoundError({ detail: `Nothing answers to gameweek ${week} of the season.` })
  return found
})

export const weekRange = Effect.fn("PremierLeague.weekRange")(function* (week: number, current: number) {
  const gameweeks = yield* (yield* FplClient).gameweeks
  return { week, current, first: 1, last: Math.max(gameweeks.length, current) } satisfies WeekRange
})

// ── the squads in it ──────────────────────────────────────────────────

/** Logged and carried on from: an enrichment that will not load, never the page. */
const without = <A>(what: string, fallback: A) => (error: FplFailure) => Effect.as(Effect.logWarning(`${what}: ${error.detail}`), fallback)

/** Your head-to-head tie that gameweek; none in a classic league, or where it will not load. */
export const tie = Effect.fn("PremierLeague.tie")(function* (leagueId: string, entryId: number, week: number) {
  const client = yield* FplClient
  const league = leagueOf(yield* client.entry(entryId), leagueId)
  if (league === null || !league.isH2h) return null
  return yield* client.h2hMatch(league.id, entryId, week).pipe(
    Effect.map(Option.getOrNull),
    Effect.catch(without("Skipping the head-to-head opponent", null)),
  )
})

/** Each entry's head-to-head record now, by entry id; empty where the table will not load. */
export const records = Effect.fn("PremierLeague.records")(function* (leagueId: string) {
  return yield* (yield* FplClient).standings(Math.trunc(Number(leagueId)), true).pipe(
    Effect.map((table) => new Map(table.map((row) => [row.entry, Fpl.record(row)] as const)) as ReadonlyMap<number, string>),
    Effect.catch(without("Showing the tie without records, the table would not load", new Map<number, string>())),
  )
})

/** The squad your opponent picked for `week`; none without a tie, or where it will not load. */
export const tieRoster = (found: Fpl.H2HMatch | null, week: number) =>
  found === null
    ? Effect.succeed(null)
    : squadOf(found.opponentEntry, week).pipe(Effect.catch(without("Skipping the head-to-head opponent's squad", null)))

/** What FPL credited the gameweek with; none where its history will not say. */
export const pointsIn = Effect.fn("PremierLeague.pointsIn")(function* (entryId: number, week: number) {
  return yield* (yield* FplClient).history(entryId).pipe(
    Effect.map((history) => history.find((row) => row.event === week)?.points ?? null),
    Effect.catch(without(`Continuing without gameweek ${week}'s points`, null)),
  )
})

/** What the squad has actually scored, or nothing before a ball is kicked. */
export const livePoints = (gameweek: number) =>
  Effect.flatMap(FplClient, (client) => client.live(gameweek)).pipe(
    Effect.catch(without("Continuing without live points", new Map<number, Fpl.LiveStat>() as ReadonlyMap<number, Fpl.LiveStat>)),
  )

// ── the week view ─────────────────────────────────────────────────────

/** A double-figure haul is a week made; two points is an appearance and no more. */
export const HAUL = 10
export const BLANK = 2

/** What one row is projected for the gameweek shown, multiplied as its points would be; null where FPL says nothing. */
export type Projected = (pick: Fpl.Pick, player: Fpl.Player) => number | null

/** One gameweek's two sides, and how far it has got. */
export interface Week {
  readonly mine: Roster
  readonly mineSide: Side
  readonly opponent: Side | null
  readonly fixtures: ReadonlyMap<string, ReadonlyArray<Fpl.Opponent>>
  /** The tie's score, yours first, once under way. */
  readonly score: readonly [number, number] | null
  readonly scored: number | null
  readonly toCome: boolean
  readonly final: boolean
  readonly window: string
}

/** Final once every match his club has this gameweek is over, live from the first kickoff. */
export const scoring = (opponents: ReadonlyArray<Fpl.Opponent>, stat: Fpl.LiveStat | undefined): SpotScoring => {
  if (opponents.length > 0 && opponents.every((o) => o.finished)) return "final"
  if (opponents.some((o) => o.started) || (stat !== undefined && Fpl.hasPlayed(stat))) return "live"
  return "projected"
}

/** A haul is worth seeing, and so is a blank; before he plays, a flag or a missing fixture. */
export const spotTone = (points: number | null, flag: string, blank: boolean): Tone => {
  if (points === null) return flag || blank ? "warning" : "neutral"
  if (points >= HAUL) return "good"
  return points <= BLANK ? "warning" : "neutral"
}

/** When his first match of the gameweek starts, or null where FPL set no time. */
export const firstKickoff = (opponents: ReadonlyArray<Fpl.Opponent>): DateTime.Utc | null =>
  opponents.reduce<DateTime.Utc | null>(
    (first, o) => (o.kickoff !== null && (first === null || DateTime.isLessThan(o.kickoff, first)) ? o.kickoff : first),
    null,
  )

/** One row: what he was projected for this gameweek, and once his match is on, what he has scored. */
export const spot = (
  pick: Fpl.Pick,
  player: Fpl.Player,
  fixtures: ReadonlyMap<string, ReadonlyArray<Fpl.Opponent>>,
  live: ReadonlyMap<number, Fpl.LiveStat>,
  projected: Projected = projectedOf,
): Spot => {
  const flag = Fpl.availability(player)
  const stat = live.get(player.id)
  const opponents = fixtures.get(player.team) ?? []
  const state = scoring(opponents, stat)
  const points = state === "projected" ? null : pointsOf(pick, stat ?? Fpl.liveStat({ points: 0, minutes: 0 }))
  const expected = projected(pick, player)
  const kickoff = state === "projected" ? firstKickoff(opponents) : null
  return Shapes.spot({
    player_id: String(player.id),
    player: player.name,
    mark: pick.isCaptain ? "C" : pick.isViceCaptain ? "VC" : "",
    detail: `${player.position} · ${player.team} ${fixtureText(opponents)}${flag ? ` · ${flag}` : ""}`,
    value: points !== null ? `${points} pts` : expected !== null ? `${Py.fixed(expected, 1)} xPts` : "—",
    tone: spotTone(points, flag, opponents.length === 0),
    scoring: state,
    scored: points === null ? "" : String(points),
    projection: expected === null ? "" : Py.fixed(expected, 1),
    kickoff: kickoff === null ? null : Timestamps.formatWire(kickoff),
    games_left: opponents.filter((o) => !o.started).length,
  })
}

export const spots = (
  squad: Roster,
  starting: boolean,
  fixtures: ReadonlyMap<string, ReadonlyArray<Fpl.Opponent>>,
  live: ReadonlyMap<number, Fpl.LiveStat>,
  projected: Projected = projectedOf,
): Array<Spot> =>
  squad.picked.filter(([pick]) => Fpl.isStarting(pick) === starting).map(([pick, player]) => spot(pick, player, fixtures, live, projected))

/** A side's projection until one of its eleven has kicked off, then what it has scored beside it. */
export const sidePoints = (
  scored: number | null,
  squad: Roster,
  fixtures: ReadonlyMap<string, ReadonlyArray<Fpl.Opponent>>,
  projected: Projected,
): string => {
  const known = squad.picked
    .filter(([pick]) => Fpl.isStarting(pick))
    .map(([pick, player]) => projected(pick, player))
    .filter((figure): figure is number => figure !== null)
  const projection = known.length > 0 ? `${Py.fixed(Py.sum(known), 1)} proj` : ""
  const kicked = starters(squad).some((player) => (fixtures.get(player.team) ?? []).some((o) => o.started))
  if (scored === null && !kicked) return projection
  return [`${scored || 0} pts`, projection].filter((part) => part !== "").join(" · ")
}

/** The projection a browsed gameweek has: each player's worth for the next one alone, none before or after it. */
export const projectedFor = (week: number, current: number, value: Value): Projected =>
  week !== current + 1 ? () => null : (pick, player) => value(player) * Math.max(pick.multiplier, 1)

/** Which gameweek, and where it stands: final, in progress, or when it locks (UTC, as FPL publishes). */
export const windowOf = (gameweek: Fpl.Gameweek, final: boolean, begun: boolean): string => {
  if (final) return `${gameweek.name} · final`
  if (begun) return `${gameweek.name} · in progress`
  return `${gameweek.name} · deadline ${atTime(gameweek.deadline)}`
}

/** A gameweek to come by its deadline; one under way or played by its score, and FPL's average once there is one. */
export const browsedHeadline = (gameweek: Fpl.Gameweek, week: Week): Array<Stat> => {
  if (week.toCome) return [Make.stat({ label: "Deadline", value: atTime(gameweek.deadline) })]
  const stats: Array<Stat> = []
  if (week.score !== null) stats.push(Make.stat({ label: week.final ? "Final" : "Live", value: `${week.score[0]} – ${week.score[1]}` }))
  else if (week.scored !== null) stats.push(Make.stat({ label: "Points", value: String(week.scored) }))
  if (gameweek.averageScore) stats.push(Make.stat({ label: "Average", value: String(gameweek.averageScore) }))
  return stats
}

/**
 * Both sides of one gameweek, as far as it has got: played, under way, or to
 * come. `latest` is the latest gameweek with published picks; one after it is
 * shown with the squads as last picked, projected at each player's worth.
 */
export const gather = Effect.fn("PremierLeague.gather")(function* (
  entryId: number,
  leagueId: string,
  gameweek: Fpl.Gameweek,
  latest: number,
  value: Value,
) {
  const client = yield* FplClient
  const toCome = gameweek.id > latest
  const squadWeek = toCome ? latest : gameweek.id
  const mine = yield* squadOf(entryId, squadWeek)
  const weekFixtures = yield* client.fixtures(gameweek.id)
  const live: ReadonlyMap<number, Fpl.LiveStat> = toCome ? new Map() : yield* livePoints(gameweek.id)
  const projected = gameweek.id === latest ? projectedOf : projectedFor(gameweek.id, latest, value)
  const final = !toCome && (gameweek.id < latest || (yield* over(gameweek)))
  // Minutes stand in for a kickoff where the fixtures were read before it.
  const begun =
    final || (!toCome && (weekFixtures.some((f) => f.started) || [...live.values()].some(Fpl.hasPlayed)))
  const found = yield* tie(leagueId, entryId, gameweek.id)
  const score = tieScore(found, begun)
  const scored = !final
    ? begun
      ? scoredOf(mine, live)
      : null
    : score !== null
      ? score[0]
      : yield* pointsIn(entryId, gameweek.id)
  const fixtures = fixturesByClub(weekFixtures, players(mine).map((p) => p.team))
  // Only a head-to-head league keeps records, and only it has a tie.
  const standing: ReadonlyMap<number, string> = found !== null ? yield* records(leagueId) : new Map()
  const detail = squadWeek === gameweek.id ? `GW${gameweek.id}` : `GW${squadWeek} picks`
  const mineSide = Shapes.side({
    name: (yield* client.entry(entryId)).name,
    record: standing.get(entryId) ?? "",
    detail,
    points: sidePoints(scored, mine, fixtures, projected),
    lineup: spots(mine, true, fixtures, live, projected),
    bench: spots(mine, false, fixtures, live, projected),
  })
  let opponent: Side | null = null
  const theirs = found === null ? null : yield* tieRoster(found, squadWeek)
  if (found !== null && theirs !== null) {
    const theirFixtures = fixturesByClub(weekFixtures, players(theirs).map((p) => p.team))
    opponent = Shapes.side({
      name: found.opponentName,
      record: standing.get(found.opponentEntry) ?? "",
      detail,
      // The game's own total rather than a sum of the rows: it already accounts for auto-subs.
      points: sidePoints(score === null ? null : score[1], theirs, theirFixtures, projected),
      lineup: spots(theirs, true, theirFixtures, live, projected),
      bench: spots(theirs, false, theirFixtures, live, projected),
    })
  }
  return {
    mine,
    mineSide,
    opponent,
    fixtures,
    score,
    scored,
    toCome,
    final,
    window: windowOf(gameweek, final, begun),
  } satisfies Week
})

/**
 * Any other gameweek: one played with the fifteen picked for it and what each
 * scored, one to come with the squad as it stands against its fixtures.
 */
export const browsed = Effect.fn("PremierLeague.browsed")(function* (entryId: number, leagueId: string, week: number, value: Value) {
  const gameweek = yield* numbered(week)
  const shown = yield* gather(entryId, leagueId, gameweek, (yield* picked).id, value)
  return Shapes.summary({
    headline: browsedHeadline(gameweek, shown),
    mine: shown.mineSide,
    opponent: shown.opponent,
    result: shown.final && shown.score !== null ? Shapes.onPoints(shown.score[0], shown.score[1]) : null,
    window: shown.window,
    weeks: yield* weekRange(week, (yield* focus).id),
  })
})

// ── the gameweek in focus ─────────────────────────────────────────────

/** Only what is worth watching: a blank gameweek and a double, the two cases that change what a squad is worth. */
export const warnings = (fixtures: ReadonlyMap<string, ReadonlyArray<Fpl.Opponent>>): Array<Stat> => {
  const notable: Array<Stat> = []
  for (const [club, opponents] of fixtures) {
    if (opponents.length === 0) notable.push(Make.stat({ label: club, value: "blank gameweek", tone: "warning" }))
    else if (opponents.length > 1) notable.push(Make.stat({ label: club, value: `double gameweek — ${fixtureText(opponents)}`, tone: "good" }))
  }
  return notable
}

/**
 * What the gameweek turns on before its deadline (`prompt.headline`): the
 * eleven, the armband, and the money and moves left. Points left on the bench
 * is the only figure that warns, and only when the eleven set is behind the best.
 */
export const headline = (
  squad: Fpl.Squad,
  allowance: number,
  best: Lineup,
  currentPoints: number,
  upcoming: Fpl.Gameweek,
  value: Value,
): Array<Stat> => {
  const behind = Py.round(best.points - currentPoints, 1)
  const stats = [
    // In UTC, which is what the API states.
    Make.stat({ label: "Deadline", value: `${atTime(upcoming.deadline)} UTC` }),
    behind > 0
      ? Make.stat({ label: "Lineup", value: `${Py.fixed(currentPoints, 1)} · best ${Py.fixed(best.points, 1)} pts`, tone: "warning" })
      : Make.stat({ label: "Lineup", value: `${Py.fixed(currentPoints, 1)} pts` }),
  ]
  if (best.captain !== null) {
    const vice = best.vice !== null ? ` · vice ${best.vice.name}` : ""
    stats.push(Make.stat({ label: "Captain", value: `${best.captain.name} ${Py.fixed(value(best.captain) * 2, 1)}${vice}` }))
  }
  return [
    ...stats,
    Make.stat({ label: "Bank", value: Fpl.asMillions(squad.bank) }),
    Make.stat({ label: "Free transfers", value: String(allowance), tone: allowance ? "good" : "neutral" }),
  ]
}

/** One chip as the gameweek in focus finds it, from each of its windows. */
export const chipStat = (windows: ReadonlyArray<Fpl.Chip>, spent: ReadonlyMap<Fpl.Chip, number | null>, gameweek: number): Stat => {
  const label = Fpl.chipLabel(windows[0]!.name)
  const now = windows.find((w) => Fpl.covers(w, gameweek))
  const later = windows.find((w) => w.startEvent > gameweek)
  const lost = windows.some((w) => w.stopEvent < gameweek && spent.get(w) === null)
  const suffix = lost ? " · one expired unplayed" : ""
  if (now !== undefined && spent.get(now) === null) {
    return Make.stat({ label, value: `available until GW${now.stopEvent}${suffix}`, tone: "good" })
  }
  if (now !== undefined) {
    const again = later !== undefined ? ` · again from GW${later.startEvent}` : ""
    return Make.stat({ label, value: `played GW${spent.get(now)}${again}${suffix}` })
  }
  if (later !== undefined) return Make.stat({ label, value: `from GW${later.startEvent}${suffix}` })
  const last = windows[windows.length - 1]!
  if (spent.get(last) !== null) return Make.stat({ label, value: `played GW${spent.get(last)}` })
  return Make.stat({ label, value: "expired", tone: "warning" })
}

/** What is left of the season's chips, and what has become of the rest; none where they will not load. */
export const chipGroup = Effect.fn("PremierLeague.chips")(function* (entryId: number, gameweek: number) {
  const client = yield* FplClient
  const loaded = yield* Effect.all([client.chips, client.chipsPlayed(entryId)]).pipe(
    Effect.map(Option.some),
    Effect.catch((error) => Effect.as(Effect.logWarning(`Continuing without chips: ${error.detail}`), Option.none())),
  )
  if (Option.isNone(loaded)) return null
  const [issued, played] = loaded.value
  if (issued.length === 0) return null
  const stats: Array<Stat> = []
  const closing: Array<number> = []
  for (const name of new Set(issued.map((c) => c.name))) {
    const windows = Py.sorted(
      issued.filter((c) => c.name === name),
      (c) => c.startEvent,
    )
    const spent = new Map(windows.map((w) => [w, played.find((p) => p.name === name && Fpl.covers(w, p.event))?.event ?? null] as const))
    const stat = chipStat(windows, spent, gameweek)
    stats.push(stat)
    const now = windows.find((w) => Fpl.covers(w, gameweek))
    if (stat.tone === "good" && now !== undefined && now.stopEvent < windows[windows.length - 1]!.stopEvent) closing.push(now.stopEvent)
  }
  let note = `${stats.filter((stat) => stat.tone === "good").length} available`
  if (closing.length > 0) {
    const first = Math.min(...closing)
    const found = (yield* client.gameweeks).find((g) => g.id === first)
    if (found !== undefined) note += ` · this half's expire at the GW${first} deadline, ${atTime(found.deadline)} UTC`
  }
  return Make.statGroup({ title: "Chips", stats, note })
})

/**
 * The gameweek in focus (`week.summary`): both squads, the fixtures, and what
 * to do before the next deadline. `best` is the eleven `value` picks, `free`
 * the transfers left against it, `actions` the list.
 */
export const summary = Effect.fn("PremierLeague.summary")(function* (
  entryId: number,
  leagueId: string,
  value: Value,
  best: Lineup,
  free: number,
  actions: ReadonlyArray<Action>,
) {
  const client = yield* FplClient
  const shownFocus = yield* focus
  const week = yield* gather(entryId, leagueId, shownFocus, (yield* picked).id, value)
  const upcoming = yield* client.upcomingGameweek
  return Shapes.summary({
    headline: headline(week.mine.squad, free, best, pointsWithCaptain(starters(week.mine), captain(week.mine), value), upcoming, value),
    mine: week.mineSide,
    opponent: week.opponent,
    actions,
    fixtures: warnings(week.fixtures),
    boosts: yield* chipGroup(entryId, shownFocus.id),
    window: week.window,
    weeks: yield* weekRange(shownFocus.id, shownFocus.id),
  })
})
