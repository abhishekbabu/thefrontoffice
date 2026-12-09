import { Make, Py, type RoleDependence } from "@fo/domain"
import { Fpl, type FplFailure, FplClient } from "@fo/platforms"
import { DateTime, Effect } from "effect"
import * as Shared from "../shared/Teammates"
import { expectedReturn } from "./News"
import { likely, plays } from "./Rules"

/**
 * Whose absence an FPL player's points hang on, and what he has scored
 * without them (`premier_league/teammates.py`). A teammate counts where he
 * is a regular at the player's position (`REGULAR` of his club's finished
 * matches started) and is out or in doubt now, or sat out one of the club's
 * last `ROLE_GAMES` matches.
 */

/** The share of his club's finished matches a player has to have started for his absence to be weighed. */
export const REGULAR = 0.6
/** How many of the club's latest matches an absence is looked for in. */
export const ROLE_GAMES = 3
/** Minutes under which a teammate's match reads as one he missed. */
export const LEFT_EARLY = 30

/** One match a player took the field in, as a split reads it. */
export interface Outing extends Shared.Outing {
  readonly points: number
}

/** The season's finished matches: which one a log row was, for which club, and how many each club has played. */
export interface Matches {
  /** (gameweek, opponent, at home) to (the match's place, his club). */
  readonly byRow: ReadonlyMap<string, readonly [number, string]>
  readonly played: ReadonlyMap<string, number>
}

const rowKey = (event: number, opponent: string, home: boolean) => `${event}|${opponent}|${home}`

/** The finished matches among `fixtures`, each placed in the order they were played. */
export const matches = (fixtures: ReadonlyArray<Fpl.Fixture>): Matches => {
  const done = Py.sorted(
    fixtures.filter((f) => f.finished && f.event !== null),
    (f) => [f.event ?? 0, f.kickoff === null ? 0 : DateTime.toEpochMillis(f.kickoff) / 1000],
  )
  const byRow = new Map<string, readonly [number, string]>()
  const played = new Map<string, number>()
  done.forEach((fixture, place) => {
    const event = fixture.event ?? 0
    byRow.set(rowKey(event, fixture.away, true), [place, fixture.home])
    byRow.set(rowKey(event, fixture.home, false), [place, fixture.away])
    for (const club of [fixture.home, fixture.away]) played.set(club, (played.get(club) ?? 0) + 1)
  })
  return { byRow, played }
}

/** The finished matches he played, oldest first. */
export const outings = (games: ReadonlyArray<Fpl.PlayerGame>, found: Matches): ReadonlyArray<Outing> =>
  Py.sorted(
    games.flatMap((game) => {
      const where = found.byRow.get(rowKey(game.event, game.opponent, game.home))
      if (where === undefined || game.minutes <= 0) return []
      return [{ game: where[0], team: where[1], partial: game.minutes < LEFT_EARLY, points: game.points }]
    }),
    (outing) => outing.game,
  )

/** Whether he has started `REGULAR` of his club's finished matches. */
export const regular = (player: Fpl.Player, found: Matches): boolean => {
  const club = found.played.get(player.team) ?? 0
  return club > 0 && player.starts >= REGULAR * club
}

/** 'O' ruled out, 'S' suspended, '75%' in doubt; empty where he is fit. */
export const shortStatus = (player: Fpl.Player): string => {
  if (!plays(player)) return player.status === "s" ? "S" : "O"
  if (player.chanceOfPlaying !== null && player.chanceOfPlaying < 100) return `${player.chanceOfPlaying}%`
  return ""
}

/** His points a match without a teammate, and with him. */
export interface Split {
  readonly teammate: Fpl.Player
  readonly without: number
  readonly games: number
  readonly alongside: number | null
  readonly alongsideGames: number
}

/** Whether the teammate is due to play, so the figure with him is the one that counts. */
const isBack = (split: Split) => plays(split.teammate)

/** The split as the API carries it, the teammate's return as FPL's news has it. */
export const dependenceOf = (split: Split): RoleDependence => {
  const mate = split.teammate
  const status = shortStatus(mate)
  const back = isBack(split)
  const alongside = split.alongside === null ? null : Py.fixed(split.alongside, 1)
  const name = mate.fullName || mate.name
  return Shared.dependence(
    [Make.roleTeammate({ name, player_id: String(mate.id), position: mate.position, status, expected_return: expectedReturn(mate) })],
    {
      back,
      label: Shared.heading(back, name, `${mate.position}, ${status || "back"}`),
      figures: Shared.figures(back, Py.fixed(split.without, 1), split.games, alongside, split.alongsideGames),
      measure: "pts",
      without: split.without,
      games: split.games,
      alongside: split.alongside,
      alongsideGames: split.alongsideGames,
      gain: split.alongside === null ? null : split.without - split.alongside,
      tone: Shared.tone(back, split.without, split.alongside),
    },
  )
}

/** The regulars at his club in his position, himself left out. */
export const regulars = (catalog: Iterable<Fpl.Player>, found: Matches, player: Fpl.Player): ReadonlyArray<Fpl.Player> =>
  [...catalog].filter(
    (mate) => mate.team === player.team && mate.position === player.position && mate.id !== player.id && regular(mate, found),
  )

/** The splits for a page of players, read from their logs and their clubs' regulars'. */
export interface Roles {
  readonly splits: (player: Fpl.Player) => ReadonlyArray<Split>
  readonly dependences: (player: Fpl.Player) => ReadonlyArray<RoleDependence>
}

export const roles = (
  catalog: ReadonlyMap<number, Fpl.Player>,
  found: Matches = { byRow: new Map(), played: new Map() },
  appearances: ReadonlyMap<number, ReadonlyArray<Outing>> = new Map(),
): Roles => {
  const absent = Shared.recentlyAbsent(new Map([...appearances].map(([pid, games]) => [String(pid), games])), ROLE_GAMES)
  const weighed = (player: Fpl.Player) =>
    regulars(catalog.values(), found, player).filter((mate) => !likely(mate) || absent.has(String(mate.id)))
  const split = (player: Fpl.Player, mate: Fpl.Player): Split | null => {
    const parted = Shared.parted(appearances.get(player.id) ?? [], appearances.get(mate.id) ?? [], player.team)
    if (parted.without.length === 0) return null
    return {
      teammate: mate,
      without: Py.mean(parted.without.map((game) => game.points)),
      games: parted.without.length,
      alongside: parted.alongside.length > 0 ? Py.mean(parted.alongside.map((game) => game.points)) : null,
      alongsideGames: parted.alongside.length,
    }
  }
  const splits = (player: Fpl.Player) =>
    Py.sorted(
      weighed(player).flatMap((mate) => {
        const found = split(player, mate)
        return found === null ? [] : [found]
      }),
      (s) => [isBack(s), -Math.abs(s.without - (s.alongside || s.without))],
    )
  return { splits, dependences: (player) => splits(player).map(dependenceOf) }
}

/**
 * The splits for `players`: their logs and their clubs' regulars' in their
 * positions, one parallel batch. Enrichment: a log that will not load leaves
 * its player without splits, a season that will not load leaves every one
 * without, never the page.
 */
export const read = Effect.fn("PremierLeague.teammates")(function* (players: ReadonlyArray<Fpl.Player>) {
  const client = yield* FplClient
  const catalog = yield* client.players
  const season = yield* Effect.all([client.seasonFixtures, client.gameweeks]).pipe(
    Effect.map(([fixtures, gameweeks]) => ({ found: matches(fixtures), over: gameweeks.filter((week) => week.finished).map((week) => week.id) })),
    Effect.catch((error: FplFailure) =>
      Effect.as(Effect.logWarning(`Reading no teammate splits, the season will not load: ${error.detail}`), null),
    ),
  )
  if (season === null || season.over.length === 0 || players.length === 0) return roles(catalog)
  const wanted = new Set<number>()
  for (const player of players) {
    wanted.add(player.id)
    for (const mate of regulars(catalog.values(), season.found, player)) wanted.add(mate.id)
  }
  const logs = yield* client.playerSummaries([...wanted], Math.max(...season.over))
  return roles(catalog, season.found, new Map([...logs.values].map(([pid, log]) => [pid, outings(log.games, season.found)])))
})
