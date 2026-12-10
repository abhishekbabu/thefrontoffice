import { Fpl, FplClient, FplError, type FplSource } from "@fo/platforms"
import { DateTime, Effect, Layer, Option } from "effect"

/**
 * The game as a fake (`FplSource`), and its records built with every field a
 * test leaves out at what the client reads for a missing one.
 */

export const instant = (iso: string) => DateTime.makeUnsafe(iso)

export const player = (fields: Partial<Fpl.Player> & Pick<Fpl.Player, "id">): Fpl.Player => ({
  name: `P${fields.id}`,
  fullName: `Player ${fields.id}`,
  position: "MID",
  team: "ARS",
  cost: 50,
  expectedPoints: 0,
  expectedThis: 0,
  form: 0,
  pointsPerGame: 0,
  totalPoints: 0,
  selectedBy: 0,
  status: "a",
  news: "",
  chanceOfPlaying: null,
  minutes: 0,
  starts: 0,
  goals: 0,
  assists: 0,
  cleanSheets: 0,
  goalsConceded: 0,
  saves: 0,
  bonus: 0,
  bonusPoints: 0,
  yellowCards: 0,
  redCards: 0,
  penaltiesOrder: null,
  cornersOrder: null,
  freekicksOrder: null,
  priceChange: 0,
  transfersIn: 0,
  transfersOut: 0,
  expectedGoals: 0,
  expectedAssists: 0,
  expectedGoalInvolvements: 0,
  expectedGoalsConceded: 0,
  ictIndex: 0,
  code: 0,
  startCost: null,
  newsAdded: null,
  defensiveContribution: 0,
  defensiveContributionPer90: 0,
  priceProgress: 0,
  priceTonight: null,
  priceLockedUntil: null,
  ...fields,
})

export const gameweek = (id: number, deadline: string, fields: Partial<Fpl.Gameweek> = {}): Fpl.Gameweek => ({
  id,
  name: `Gameweek ${id}`,
  deadline: instant(deadline),
  isCurrent: false,
  finished: false,
  averageScore: 0,
  ...fields,
})

export const fixture = (event: number | null, home: string, away: string, fields: Partial<Fpl.Fixture> = {}): Fpl.Fixture => ({
  event,
  home,
  away,
  homeDifficulty: 3,
  awayDifficulty: 3,
  kickoff: null,
  started: false,
  finished: false,
  homeScore: 0,
  awayScore: 0,
  ...fields,
})

export const pick = (element: number, position: number, fields: Partial<Fpl.Pick> = {}): Fpl.Pick => ({
  element,
  position,
  multiplier: position <= 11 ? 1 : 0,
  isCaptain: false,
  isViceCaptain: false,
  ...fields,
})

export const squad = (picks: ReadonlyArray<Fpl.Pick>, fields: Partial<Fpl.Squad> = {}): Fpl.Squad => ({
  gameweek: 1,
  picks,
  bank: 0,
  value: 1000,
  transfersMade: 0,
  transfersCost: 0,
  pointsOnBench: 0,
  activeChip: "",
  automaticSubs: [],
  ...fields,
})

export const stat = (fields: Partial<Fpl.LiveStat> = {}): Fpl.LiveStat => Fpl.liveStat({ points: 0, minutes: 0, ...fields })

const missing = (what: string) => Effect.fail(new FplError({ detail: `The fake holds no ${what}.` }))

/** A game holding `data`; anything a test did not give is FPL's error, as a read that would not load. */
export const source = (data: Partial<FplSource> = {}): FplSource => ({
  currentGameweek: Effect.succeed(Option.none()),
  upcomingGameweek: missing("upcoming gameweek"),
  gameweeks: Effect.succeed([]),
  players: Effect.succeed(new Map()),
  clubs: Effect.succeed(new Map()),
  chips: Effect.succeed([]),
  entry: () => missing("entry"),
  squad: () => missing("squad"),
  history: () => Effect.succeed([]),
  chipsPlayed: () => Effect.succeed([]),
  transfers: () => Effect.succeed([]),
  standings: () => Effect.succeed([]),
  h2hMatch: () => Effect.succeed(Option.none()),
  h2hSeason: () => Effect.succeed(new Map()),
  fixtures: () => Effect.succeed([]),
  seasonFixtures: Effect.succeed([]),
  live: () => Effect.succeed(new Map()),
  results: () => Effect.succeed(new Map()),
  playerSummaries: () => Effect.succeed({ values: new Map(), failures: new Map() }),
  ...data,
})

export const game = (data: Partial<FplSource> = {}) => Layer.succeed(FplClient, source(data))

export const catalog = (...players: ReadonlyArray<Fpl.Player>): ReadonlyMap<number, Fpl.Player> => new Map(players.map((p) => [p.id, p]))
