import { Py } from "@fo/domain"
import { Fpl } from "@fo/platforms"
import { DateTime } from "effect"

/**
 * The rules of the game (`premier_league/rules.py`): who plays, what a pick
 * scores, the squads, the best eleven and its armbands, the auto-subs, and
 * what a transfer costs and gains. Everything else in the competition asks
 * here rather than restating a rule, so the market, the lineups, the to-do
 * list and the live score cannot disagree about one.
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

/** Every legal distribution of eleven players across the four positions. */
export const formations = (): ReadonlyArray<Readonly<Record<string, number>>> => {
  const legal: Array<Record<string, number>> = []
  const [gkMin, gkMax] = Fpl.FORMATION_LIMITS["GKP"]!
  const [defMin, defMax] = Fpl.FORMATION_LIMITS["DEF"]!
  const [midMin, midMax] = Fpl.FORMATION_LIMITS["MID"]!
  const [fwdMin, fwdMax] = Fpl.FORMATION_LIMITS["FWD"]!
  for (let goalkeepers = gkMin; goalkeepers <= gkMax; goalkeepers++) {
    for (let defenders = defMin; defenders <= defMax; defenders++) {
      for (let midfielders = midMin; midfielders <= midMax; midfielders++) {
        const forwards = Fpl.STARTING_SIZE - goalkeepers - defenders - midfielders
        if (fwdMin <= forwards && forwards <= fwdMax) legal.push({ GKP: goalkeepers, DEF: defenders, MID: midfielders, FWD: forwards })
      }
    }
  }
  return legal
}

/** The outfield positions, in the order a lineup lists them: the order auto-subs look for a place in. */
export const OUTFIELD: ReadonlyArray<string> = ["DEF", "MID", "FWD"]

type Counts = ReadonlyArray<number>

const shifted = (counts: Counts, at: number, by: number): Counts => counts.map((n, i) => (i === at ? n + by : n))

/** `into[key] += chance`, a dict kept in insertion order as Python's is; a nought adds no key. */
const add = <V>(into: Map<string, readonly [V, number]>, key: string, value: V, chance: number) => {
  if (chance === 0) return
  into.set(key, [value, (into.get(key)?.[1] ?? 0) + chance])
}

/** The first position in the lineup with a starter who did not play, whose place a `position` can take. */
const placeFor = (position: string, gone: Counts, lineup: Counts): number | undefined => {
  for (const [at, outfield] of OUTFIELD.entries()) {
    if (gone[at]! > 0 && (outfield === position || lineup[at]! - 1 >= Fpl.FORMATION_LIMITS[outfield]![0])) return at
  }
  return undefined
}

type State = readonly [gone: Counts, lineup: Counts]

const stateKey = ([gone, lineup]: State) => `${gone.join()}|${lineup.join()}`

/**
 * Each bench player's chance of coming on, by the game's auto-sub rules, from
 * each player's chance of not playing (`substitution_chances`): exact, not
 * sampled. `starters` and `bench` are (position, chance he does not play)
 * pairs, the bench in the order the manager set it.
 */
export const substitutionChances = (
  starters: ReadonlyArray<readonly [string, number]>,
  bench: ReadonlyArray<readonly [string, number]>,
): Array<number> => {
  const chances = bench.map(() => 0)
  let keeperMisses = 1
  for (const [position, misses] of starters) if (position === "GKP") keeperMisses *= misses
  const counts = OUTFIELD.map((q) => starters.filter(([p]) => p === q).length)
  let missing = new Map<string, readonly [Counts, number]>([["0,0,0", [[0, 0, 0], 1]]])
  for (const [position, misses] of starters) {
    const at = OUTFIELD.indexOf(position)
    if (at < 0) continue
    const spread = new Map<string, readonly [Counts, number]>()
    for (const [gone, chance] of missing.values()) {
      add(spread, gone.join(), gone, chance * (1 - misses))
      const more = shifted(gone, at, 1)
      add(spread, more.join(), more, chance * misses)
    }
    missing = spread
  }
  let states = new Map<string, readonly [State, number]>(
    [...missing.values()].map(([gone, p]) => [stateKey([gone, counts]), [[gone, counts], p]] as const),
  )
  for (const [i, [position, misses]] of bench.entries()) {
    if (position === "GKP") {
      chances[i] = keeperMisses * (1 - misses)
      continue
    }
    const after = new Map<string, readonly [State, number]>()
    for (const [state, chance] of states.values()) {
      const [gone, lineup] = state
      add(after, stateKey(state), state, chance * misses)
      const place = placeFor(position, gone, lineup)
      if (place === undefined) {
        add(after, stateKey(state), state, chance * (1 - misses))
        continue
      }
      chances[i]! += chance * (1 - misses)
      const next: State = [shifted(gone, place, -1), shifted(shifted(lineup, place, -1), OUTFIELD.indexOf(position), 1)]
      add(after, stateKey(next), next, chance * (1 - misses))
    }
    states = after
  }
  return chances
}

export const bench = (roster: Roster): ReadonlyArray<Fpl.Player> =>
  roster.picked.filter(([pick]) => !Fpl.isStarting(pick)).map(([, player]) => player)

export const vice = (roster: Roster): Fpl.Player | null => roster.picked.find(([pick]) => pick.isViceCaptain)?.[1] ?? null

/** A starting eleven, its armbands, and the bench behind it. */
export interface Lineup {
  readonly starters: ReadonlyArray<Fpl.Player>
  readonly bench: ReadonlyArray<Fpl.Player>
  readonly captain: Fpl.Player | null
  readonly vice: Fpl.Player | null
  /** The shape in the game's own notation, outfielders only: '3-5-2'. */
  readonly formation: string
  /** Expected points with the captain counted twice. */
  readonly points: number
}

/** What an eleven expects, counting its captain twice: every comparison between two lineups goes through here. */
export const pointsWithCaptain = (starters: ReadonlyArray<Fpl.Player>, captain: Fpl.Player | null, value: Value): number =>
  Py.round(Py.sum(starters.map(value)) + (captain !== null ? value(captain) : 0), 2)

/** The captain and vice: the two starters worth most, never one unlikely to start where two others are likely. */
export const armbands = (starters: ReadonlyArray<Fpl.Player>, value: Value): readonly [Fpl.Player | null, Fpl.Player | null] => {
  const ranked = Py.sorted(starters, (p) => [!likely(p), -value(p), p.name])
  return [ranked[0] ?? null, ranked[1] ?? null]
}

const POSITIONS = ["GKP", "DEF", "MID", "FWD"] as const

/** The highest-expecting legal eleven from a fifteen, by `value`: searched over every legal formation. */
export const bestLineup = (squad: ReadonlyArray<Fpl.Player>, value: Value): Lineup => {
  const byPosition = new Map<string, Array<Fpl.Player>>()
  for (const player of squad) byPosition.set(player.position, [...(byPosition.get(player.position) ?? []), player])
  for (const [position, found] of byPosition) byPosition.set(position, Py.sorted(found, (p) => [-value(p), -p.form, p.name]))
  let best: ReadonlyArray<Fpl.Player> = []
  let bestTotal = -1
  let bestShape: Readonly<Record<string, number>> | undefined
  for (const shape of formations()) {
    if (POSITIONS.some((pos) => (byPosition.get(pos)?.length ?? 0) < shape[pos]!)) continue
    const eleven = POSITIONS.flatMap((pos) => byPosition.get(pos)!.slice(0, shape[pos]!))
    const total = Py.sum(eleven.map(value))
    if (total > bestTotal) [best, bestTotal, bestShape] = [eleven, total, shape]
  }
  const starting = new Set(best.map((p) => p.id))
  // Goalkeepers can only be substituted for goalkeepers, so the reserve keeper sits apart from the ordered outfield bench.
  const benched = Py.sorted(
    squad.filter((p) => !starting.has(p.id)),
    (p) => [p.position !== "GKP", -value(p)],
  )
  const [captain, viceCaptain] = armbands(best, value)
  return {
    starters: best,
    bench: benched,
    captain,
    vice: viceCaptain,
    formation: bestShape === undefined ? "" : OUTFIELD.map((pos) => String(bestShape[pos] ?? 0)).join("-"),
    points: pointsWithCaptain(best, captain, value),
  }
}

/** A player who should start, the one they displace, and what it gains. */
export interface LineupChange {
  readonly start: Fpl.Player
  readonly drop: Fpl.Player | null
  readonly gain: number
}

/**
 * Every swap between the eleven as set and `best`, largest gain first: like
 * for like where a position has someone on each side, the rest across
 * positions so every swap, made in any order, leaves a legal eleven.
 */
export const lineupChanges = (current: ReadonlyArray<Fpl.Player>, best: Lineup, value: Value): Array<LineupChange> => {
  const currentIds = new Set(current.map((p) => p.id))
  const bestIds = new Set(best.starters.map((p) => p.id))
  const comingIn = best.starters.filter((p) => !currentIds.has(p.id))
  const goingOut = current.filter((p) => !bestIds.has(p.id))
  const strongestFirst = (found: ReadonlyArray<Fpl.Player>) => Py.sorted(found, (p) => [-value(p), p.name])
  const change = (start: Fpl.Player, drop: Fpl.Player | null): LineupChange => ({
    start,
    drop,
    gain: Py.round(value(start) - (drop !== null ? value(drop) : 0), 2),
  })
  const changes: Array<LineupChange> = []
  let unpairedIn: Array<Fpl.Player> = []
  let unpairedOut: Array<Fpl.Player> = []
  for (const position of Object.keys(Fpl.FORMATION_LIMITS)) {
    const ins = strongestFirst(comingIn.filter((p) => p.position === position))
    const outs = strongestFirst(goingOut.filter((p) => p.position === position)).reverse()
    const pairs = Math.min(ins.length, outs.length)
    for (let i = 0; i < pairs; i++) changes.push(change(ins[i]!, outs[i]!))
    unpairedIn = [...unpairedIn, ...ins.slice(pairs)]
    unpairedOut = [...unpairedOut, ...outs.slice(pairs)]
  }
  // Each position left over is in surplus on one side only, so any pairing across them is legal.
  unpairedIn = strongestFirst(unpairedIn)
  unpairedOut = strongestFirst(unpairedOut).reverse()
  unpairedIn.forEach((player, i) => changes.push(change(player, unpairedOut[i] ?? null)))
  const kept = changes.filter((c) => !(c.drop !== null && c.drop.position === c.start.position && c.gain === 0))
  return Py.sorted(kept, (c) => -c.gain)
}

/** How many replacements to list for any one outgoing player. */
export const MAX_OPTIONS_PER_PLAYER = 3

/** Players a squad may hold from any one club. */
export const MAX_PER_CLUB = 3

/** What the game pays for a player, in tenths of a million: a fall in full, a rise halved and rounded down. */
export const sellingPrice = (bought: number, now: number): number => (now <= bought ? now : bought + Math.floor((now - bought) / 2))

/**
 * What each owned player was bought for, by element id: the latest transfer
 * that brought him in, a Free Hit week's pricing nobody; never transferred in,
 * the season's opening price, or his current one where that is unknown.
 */
export const purchasePrices = (
  owned: ReadonlyArray<Fpl.Player>,
  transfers: ReadonlyArray<Fpl.TransferMade>,
  chips: ReadonlyArray<Fpl.ChipPlay>,
): ReadonlyMap<number, number> => {
  const freeHitWeeks = new Set(chips.filter((chip) => chip.name === "freehit").map((chip) => chip.event))
  const bought = new Map<number, Fpl.TransferMade>()
  for (const transfer of transfers) {
    if (freeHitWeeks.has(transfer.event)) continue
    const latest = bought.get(transfer.elementIn)
    if (latest === undefined || DateTime.isGreaterThan(transfer.time, latest.time)) bought.set(transfer.elementIn, transfer)
  }
  return new Map(owned.map((p) => [p.id, bought.get(p.id)?.elementInCost ?? p.startCost ?? p.cost] as const))
}

/** Swapping one squad player for one who is not in the squad, and what it gains. */
export interface Transfer {
  readonly out: Fpl.Player
  readonly incoming: Fpl.Player
  /** What the game pays for `out`: his selling price, not his price. */
  readonly sale: number
  readonly gain: number
}

/** What the swap costs from the bank; negative where it frees money. */
export const transferCost = (transfer: Transfer): number => transfer.incoming.cost - transfer.sale

/** How many of the squad each club supplies. */
export const clubCounts = (squad: Iterable<Fpl.Player>): Map<string, number> => {
  const counts = new Map<string, number>()
  for (const player of squad) counts.set(player.team, (counts.get(player.team) ?? 0) + 1)
  return counts
}

/** Whether `incoming` can replace `out` without a fourth player from his club. */
export const roomAt = (clubs: ReadonlyMap<string, number>, incoming: Fpl.Player, out: Fpl.Player): boolean =>
  incoming.team === out.team || (clubs.get(incoming.team) ?? 0) < MAX_PER_CLUB

/**
 * The best single-player upgrades this squad can pay for, best gain first:
 * same-position swaps only, never a fourth player from one club, nobody in
 * `keep` sold; one row per incoming player, at most a few per outgoing one.
 */
export const affordableTransfers = (
  squad: ReadonlyArray<Fpl.Player>,
  market: ReadonlyArray<Fpl.Player>,
  bank: number,
  options: { readonly selling: ReadonlyMap<number, number>; readonly limit: number; readonly value: Value; readonly keep: ReadonlySet<string> },
): Array<Transfer> => {
  const owned = new Set(squad.map((p) => p.id))
  const clubs = clubCounts(squad)
  const candidates = new Map<string, Array<Fpl.Player>>()
  for (const player of market) {
    if (!owned.has(player.id) && plays(player)) candidates.set(player.position, [...(candidates.get(player.position) ?? []), player])
  }
  const bestByTarget = new Map<number, Transfer>()
  for (const out of squad.filter((p) => !options.keep.has(String(p.id)))) {
    for (const incoming of candidates.get(out.position) ?? []) {
      if (!roomAt(clubs, incoming, out)) continue
      const transfer: Transfer = {
        out,
        incoming,
        sale: options.selling.get(out.id) ?? out.cost,
        gain: Py.round(options.value(incoming) - options.value(out), 2),
      }
      if (transferCost(transfer) > bank || transfer.gain <= 0) continue
      const existing = bestByTarget.get(incoming.id)
      if (existing === undefined || transfer.gain > existing.gain) bestByTarget.set(incoming.id, transfer)
    }
  }
  const ranked = Py.sorted(bestByTarget.values(), (t) => t.gain, true)
  const seen = new Map<number, number>()
  const spread: Array<Transfer> = []
  for (const transfer of ranked) {
    const count = seen.get(transfer.out.id) ?? 0
    if (count >= MAX_OPTIONS_PER_PLAYER) continue
    seen.set(transfer.out.id, count + 1)
    spread.push(transfer)
  }
  return spread.slice(0, options.limit)
}
