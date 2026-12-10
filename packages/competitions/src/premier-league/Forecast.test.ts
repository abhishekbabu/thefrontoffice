import { assert, describe, it } from "@effect/vitest"
import { Fpl } from "@fo/platforms"
import { Effect, Option } from "effect"
import { seed } from "../shared/Seeds"
import { catalog, fixture, game, gameweek, pick, player, squad, stat } from "../support/Fpl"
import * as Forecast from "./Forecast"
import * as PremierLeague from "./Provider"
import { roster, substitutionChances } from "./Rules"

/**
 * The auto-sub chances CPython's `rules.substitution_chances` gave for these
 * squads, recorded once: each starter and bench player as (position, chance he
 * does not play), the bench in the order set.
 */
const substitutions: ReadonlyArray<{
  readonly starters: ReadonlyArray<readonly [string, number]>
  readonly bench: ReadonlyArray<readonly [string, number]>
  readonly chances: ReadonlyArray<number>
}> = [
  {
    "starters": [
      [
        "GKP",
        0.1
      ],
      [
        "DEF",
        0.2
      ],
      [
        "DEF",
        0.2
      ],
      [
        "DEF",
        0.2
      ],
      [
        "DEF",
        0.2
      ],
      [
        "MID",
        0.25
      ],
      [
        "MID",
        0.25
      ],
      [
        "MID",
        0.25
      ],
      [
        "MID",
        0.25
      ],
      [
        "FWD",
        0.3
      ],
      [
        "FWD",
        0.3
      ]
    ],
    "bench": [
      [
        "GKP",
        0.0
      ],
      [
        "MID",
        0.1
      ],
      [
        "DEF",
        0.5
      ],
      [
        "FWD",
        0.0
      ]
    ],
    "chances": [
      0.1,
      0.8428463999999999,
      0.3718255999999999,
      0.60448324375
    ]
  },
  {
    "starters": [
      [
        "GKP",
        1.0
      ],
      [
        "DEF",
        1.0
      ],
      [
        "DEF",
        1.0
      ],
      [
        "DEF",
        1.0
      ],
      [
        "MID",
        0.0
      ],
      [
        "MID",
        0.0
      ],
      [
        "MID",
        0.0
      ],
      [
        "MID",
        0.0
      ],
      [
        "MID",
        0.0
      ],
      [
        "FWD",
        0.5
      ],
      [
        "FWD",
        0.5
      ]
    ],
    "bench": [
      [
        "GKP",
        0.2
      ],
      [
        "FWD",
        0.0
      ],
      [
        "MID",
        1.0
      ],
      [
        "DEF",
        0.3
      ]
    ],
    "chances": [
      0.8,
      0.75,
      0.0,
      0.7
    ]
  },
  {
    "starters": [
      [
        "GKP",
        0.0
      ],
      [
        "DEF",
        0.4
      ],
      [
        "DEF",
        0.4
      ],
      [
        "DEF",
        0.4
      ],
      [
        "DEF",
        0.4
      ],
      [
        "DEF",
        0.4
      ],
      [
        "MID",
        0.4
      ],
      [
        "MID",
        0.4
      ],
      [
        "MID",
        0.4
      ],
      [
        "MID",
        0.4
      ],
      [
        "FWD",
        0.9
      ]
    ],
    "bench": [
      [
        "GKP",
        1.0
      ],
      [
        "DEF",
        0.0
      ],
      [
        "DEF",
        0.0
      ],
      [
        "MID",
        0.0
      ]
    ],
    "chances": [
      0.0,
      0.9899223040000001,
      0.9294561280000001,
      0.7682129919999998
    ]
  }
]

describe("the auto-sub chances", () => {
  for (const [i, { starters, bench, chances }] of substitutions.entries()) {
    it(`come out as Python's, case ${i}`, () => assert.deepStrictEqual(substitutionChances(starters, bench), chances))
  }
})

describe("the simulation's seed", () => {
  it("is Python's for the same week", () => {
    assert.strictEqual(seed("1", 1001, 15), 216031536156418)
    assert.strictEqual(seed("5", 7, 2), 1664842515518)
  })
})

/** Eleven starters (a keeper, four, four and two) and a bench of four, ids 1 to 15, all ARS but the forwards. */
const POSITIONS = ["GKP", "DEF", "DEF", "DEF", "DEF", "MID", "MID", "MID", "MID", "FWD", "FWD", "GKP", "DEF", "MID", "FWD"]
const PLAYERS = POSITIONS.map((position, i) => player({ id: i + 1, position, team: position === "FWD" ? "CHE" : "ARS", pointsPerGame: 4 }))
const ROSTER = roster(
  squad(POSITIONS.map((_, i) => pick(i + 1, i + 1, { isCaptain: i === 5, multiplier: i === 5 ? 3 : i < 11 ? 1 : 0 }))),
  catalog(...PLAYERS),
)

const week = (fields: Partial<Forecast.Gameweek> = {}): Forecast.Gameweek => ({
  fixtures: new Map([
    ["ARS", [Fpl.opponentOf(fixture(3, "ARS", "LIV"), "ARS")!]],
    ["CHE", []],
  ]),
  games: new Map(),
  live: new Map(),
  recentFrom: 1,
  toCome: true,
  expected: new Map(),
  published: true,
  ...fields,
})

describe("an FPL side, drawn", () => {
  it("counts the captain twice for a gameweek to come, and his multiplier once it is picked", () => {
    const ahead = Forecast.side(ROSTER, week(), "mine")
    const picked = Forecast.side(ROSTER, week({ toCome: false }), "mine")

    assert.strictEqual(ahead.filter((o) => o.player_id === "6").length, 2)
    assert.strictEqual(picked.filter((o) => o.player_id === "6").length, 3)
  })

  it("brings the bench on for a blank club's forwards, each drawn apart from the eleven", () => {
    const drawn = Forecast.side(ROSTER, week(), "mine")
    const benched = drawn.filter((o) => o.player_id.includes(":bench:"))

    // Both forwards blank: the defender comes on for one; the midfielder cannot leave the eleven without a forward.
    assert.deepStrictEqual(benched.map((o) => o.player_id), ["13:bench:mine"])
    assert.strictEqual(drawn.find((o) => o.player_id === "10")!.games, 0)
  })

  it("counts every one of the fifteen under Bench Boost, the captain as his multiplier says", () => {
    const boosted = roster(squad(ROSTER.squad.picks, { activeChip: "bboost" }), catalog(...PLAYERS))
    assert.strictEqual(Forecast.side(boosted, week({ toCome: false }), "mine").length, 17)
  })

  it("reads his range from his recent matches, scaled to his worth a match where it is to come", () => {
    const games = [
      { event: 1, points: 2, minutes: 90 },
      { event: 2, points: 6, minutes: 90 },
      { event: 2, points: 0, minutes: 0 },
    ].map((g) => ({ opponent: "LIV", home: true, goals: 0, assists: 0, cleanSheets: 0, goalsConceded: 0, saves: 0, bonus: 0, defensiveContribution: 0, expectedGoals: 0, expectedAssists: 0, ...g }))
    const him = PLAYERS[5]!
    const scaled = Forecast.outcomes(him, week({ games: new Map([[6, games]]), expected: new Map([[6, 8]]) }))
    const raw = Forecast.outcomes(him, week({ games: new Map([[6, games]]) }))
    const unpublished = Forecast.outcomes({ ...him, chanceOfPlaying: 75 }, week({ games: new Map([[6, games]]), published: false }))

    assert.deepStrictEqual(scaled.samples, [4, 12])
    assert.deepStrictEqual(raw.samples, [2, 6])
    assert.strictEqual(raw.projection, 2.67)
    assert.strictEqual(unpublished.plays, 2 / 3)
    assert.deepStrictEqual(Forecast.centred([0, 0], 5), [5])
    assert.deepStrictEqual(Forecast.centred([], 0), [])
  })

  it("rules out a player FPL rules out, and counts a starter whose match is over by whether he played", () => {
    const out = { ...PLAYERS[0]!, status: "i" }
    const over = week({ fixtures: new Map([["ARS", []]]), live: new Map([[1, stat({ points: 3, minutes: 90 })]]) })

    assert.strictEqual(Forecast.playingChance(out, week()), 0)
    assert.strictEqual(Forecast.playingChance({ ...PLAYERS[0]!, chanceOfPlaying: 75 }, week()), 0.75)
    assert.strictEqual(Forecast.matchesLeft({ ...PLAYERS[0]!, team: "LIV" }, week()), 0)
    assert.strictEqual(Forecast.miss(PLAYERS[0]!, over), 0)
    assert.strictEqual(Forecast.miss(PLAYERS[1]!, over), 1)
    assert.strictEqual(Forecast.outcomes(PLAYERS[0]!, over).floor, 3)
  })

  it("rebuilds a gameweek played from the matches before it, nothing yet kicked off", () => {
    const matchup = Forecast.played(ROSTER, ROSTER, [fixture(3, "ARS", "LIV", { started: true, finished: true })], new Map(), 3, 9)

    assert.strictEqual(matchup.seed, 9)
    assert.strictEqual(matchup.mine.find((o) => o.player_id === "1")!.games, 1)
    assert.deepStrictEqual(Forecast.everyone(ROSTER, ROSTER).length, 15)
  })
})

describe("the Premier League's tie, ready to simulate", () => {
  const h2h: Fpl.MiniLeague = { id: 5, name: "League 5", rank: 1, isPrivate: true, rankCount: null, isH2h: true }
  const entry = (leagues: ReadonlyArray<Fpl.MiniLeague>): Fpl.Entry => ({
    entryId: 7,
    name: "Seven",
    manager: "Ann",
    overallPoints: 600,
    overallRank: 1,
    currentEvent: 2,
    leagues,
  })
  const SEASON = [gameweek(1, "2026-08-15T17:30:00Z", { finished: true, isCurrent: true }), gameweek(2, "2026-08-22T10:00:00Z")]
  const playing = (leagues: ReadonlyArray<Fpl.MiniLeague>, tie = true) =>
    game({
      entry: () => Effect.succeed(entry(leagues)),
      currentGameweek: Effect.succeed(Option.some(SEASON[0]!)),
      upcomingGameweek: Effect.succeed(SEASON[1]!),
      gameweeks: Effect.succeed(SEASON),
      players: Effect.succeed(catalog(...PLAYERS)),
      squad: () => Effect.succeed(ROSTER.squad),
      fixtures: () => Effect.succeed([fixture(2, "ARS", "LIV")]),
      h2hMatch: () =>
        Effect.succeed(tie ? Option.some({ opponentEntry: 8, opponentName: "Eight", myPoints: 0, opponentPoints: 0 }) : Option.none()),
    })
  const input = (leagues: ReadonlyArray<Fpl.MiniLeague>, candidates: ReadonlyArray<string> = [], tie = true) =>
    Effect.gen(function* () {
      const provider = yield* PremierLeague.make(7, { week: () => Effect.succeedNone, keep: () => Effect.void })
      return yield* Option.getOrThrow(provider.ports.ForecastProvider).matchupInput("5", candidates)
    }).pipe(Effect.provide(playing(leagues, tie)))

  it.effect("plays the gameweek to come with last week's picks, seeded by the league, entry and gameweek", () =>
    Effect.gen(function* () {
      const found = Option.getOrThrow(yield* input([h2h]))

      assert.strictEqual(found.seed, seed("5", 7, 2))
      // The captain counts twice; the blank forwards' places go to the bench.
      assert.strictEqual(found.mine.filter((o) => o.player_id === "6").length, 2)
      assert.isTrue(found.theirs.some((o) => o.player_id === "13:bench:theirs"))
    }))

  it.effect("has nothing to simulate in a classic league, without a tie, or for candidates", () =>
    Effect.gen(function* () {
      assert.isTrue(Option.isNone(yield* input([{ ...h2h, isH2h: false }])))
      assert.isTrue(Option.isNone(yield* input([h2h], [], false)))
      assert.isTrue(Option.isNone(yield* input([h2h], ["1"])))
    }))
})

describe("what a player has scored since a gameweek", () => {
  it.effect("sums his points in every gameweek played from it, the one under way included", () =>
    Effect.gen(function* () {
      const gameweeks = [
        gameweek(1, "2026-08-15T17:30:00Z", { finished: true }),
        gameweek(2, "2026-08-22T10:00:00Z", { finished: true }),
        gameweek(3, "2026-08-29T10:00:00Z", { isCurrent: true }),
      ]
      const stats = (points: number, minutes = 90) => new Map([[6, stat({ points, minutes })]])
      const provider = yield* PremierLeague.make(7, { week: () => Effect.succeedNone, keep: () => Effect.void }).pipe(
        Effect.provide(
          game({
            gameweeks: Effect.succeed(gameweeks),
            results: (weeks) => Effect.succeed(new Map(weeks.map((week) => [week, week === 2 ? stats(0, 0) : stats(5)] as const))),
            live: () => Effect.succeed(stats(3.5)),
          }),
        ),
      )
      const port = Option.getOrThrow(provider.ports.OutcomeProvider)

      assert.deepStrictEqual(Object.entries(yield* port.scoredSince("1", ["6", "7", "x"], 1)).map(([id, s]) => [id, s.value]), [["6", "8.5 pts in 2 gameweeks"]])
      assert.deepStrictEqual(Object.values(yield* port.scoredSince("1", ["6"], 3)).map((s) => s.value), ["3.5 pts in 1 gameweek"])
    }))
})
