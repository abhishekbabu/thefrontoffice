import { assert, describe, it } from "@effect/vitest"
import { CacheUnwritableError } from "@fo/domain"
import type { ProjectionLog } from "@fo/domain"
import { Fpl, FplError } from "@fo/platforms"
import { DateTime, Effect, Option } from "effect"
import { TestClock } from "effect/testing"
import { catalog, fixture, game, gameweek, pick, player, source, squad } from "../support/Fpl"
import { leagueOf, standing } from "./League"
import * as Pregame from "./Pregame"
import * as PremierLeague from "./Provider"
import { allowance, picked } from "./Week"

/** A log of kept xP holding `kept`, recording each keep, refusing them where `refuse`. */
const log = (kept: Readonly<Record<string, number>> | null, refuse = false) => {
  const keeps: Array<readonly [string, number, Readonly<Record<string, number>>]> = []
  const pregame: ProjectionLog = {
    week: () => Effect.succeed(Option.fromNullishOr(kept)),
    keep: (season, week, projections) =>
      refuse ? Effect.fail(new CacheUnwritableError({ detail: "not ours" })) : Effect.sync(() => void keeps.push([season, week, projections])),
  }
  return { keeps, pregame }
}

const SEASON = [gameweek(1, "2026-08-15T17:30:00Z", { finished: true }), gameweek(2, "2026-08-22T10:00:00Z")]

const at = <A, E, R>(iso: string, effect: Effect.Effect<A, E, R>) =>
  Effect.gen(function* () {
    yield* TestClock.setTime(DateTime.toEpochMillis(DateTime.makeUnsafe(iso)))
    return yield* effect
  })

const league = (id: number, fields: Partial<Fpl.MiniLeague> = {}): Fpl.MiniLeague => ({
  id,
  name: `League ${id}`,
  rank: 1234,
  isPrivate: true,
  rankCount: null,
  isH2h: false,
  ...fields,
})

const entry = (leagues: ReadonlyArray<Fpl.MiniLeague>): Fpl.Entry => ({
  entryId: 7,
  name: "Seven",
  manager: "Ann",
  overallPoints: 600,
  overallRank: 1234567,
  currentEvent: 2,
  leagues,
})

describe("the gameweek's xP, kept before its deadline", () => {
  it.effect("keeps each player projected something for the gameweek next to close, over what was kept", () =>
    at(
      "2026-08-20T00:00:00Z",
      Effect.gen(function* () {
        const { keeps, pregame } = log({ "9": 1 })
        yield* Pregame.record(pregame, SEASON, [player({ id: 1, expectedPoints: 4 }), player({ id: 2 })])

        assert.deepStrictEqual(keeps, [["2026", 2, { "9": 1, "1": 4 }]])
      }),
    ))

  it.effect("keeps nothing past the last deadline, where nothing moved, or where the log refuses", () =>
    Effect.gen(function* () {
      const after = log(null)
      yield* at("2026-09-01T00:00:00Z", Pregame.record(after.pregame, SEASON, [player({ id: 1, expectedPoints: 4 })]))
      const same = log({ "1": 4 })
      yield* at("2026-08-20T00:00:00Z", Pregame.record(same.pregame, SEASON, [player({ id: 1, expectedPoints: 4 })]))
      const refused = log(null, true)
      yield* at("2026-08-20T00:00:00Z", Pregame.record(refused.pregame, SEASON, [player({ id: 1, expectedPoints: 4 })]))

      assert.deepStrictEqual([after.keeps, same.keeps, refused.keeps], [[], [], []])
      assert.strictEqual(Pregame.seasonOf([]), "")
    }))
})

describe("an FPL league's place", () => {
  it("reads a mini-league in its own format's terms, and finds none for an id that is not the entry's", () => {
    assert.strictEqual(standing(league(1, { isH2h: true, rank: 2 })), "2nd · head-to-head")
    assert.strictEqual(standing(league(1, { rankCount: 12000 })), "1,234 of 12,000")
    assert.strictEqual(standing(league(1)), "1,234")
    assert.strictEqual(leagueOf(entry([league(1)]), "1")?.id, 1)
    assert.isNull(leagueOf(entry([league(1)]), "2"))
  })
})

describe("the gameweek a squad is read at", () => {
  it.effect("refuses to read a squad before the season, and counts one transfer without the chips played", () =>
    Effect.gen(function* () {
      const before = yield* Effect.flip(picked.pipe(Effect.provide(game())))
      const free = yield* allowance(7, 3).pipe(
        Effect.provide(game({ chipsPlayed: () => Effect.fail(new FplError({ detail: "down" })) })),
      )

      assert.strictEqual(before.detail, "Season not started; no squad yet.")
      assert.strictEqual(free, 1)
    }))
})

describe("the Premier League's provider", () => {
  const open = (data: Parameters<typeof source>[0]) =>
    PremierLeague.make(7, log(null).pregame).pipe(Effect.provide(game(data)))

  it.effect("offers the overall standing to a manager in no private league, and each private one otherwise", () =>
    Effect.gen(function* () {
      const alone = yield* open({ entry: () => Effect.succeed(entry([league(314, { isPrivate: false })])) })
      const joined = yield* open({
        entry: () => Effect.succeed(entry([league(314, { isPrivate: false }), league(4, { rankCount: 8 }), league(5, { isH2h: true, rank: 1 })])),
      })

      assert.deepStrictEqual(yield* alone.core.listLeagues, [
        {
          league_id: "7",
          name: "Seven",
          detail: "overall rank 1,234,567 · 600 pts",
          url: "https://fantasy.premierleague.com/entry/7/event/1",
          public: false,
        },
      ])
      assert.deepStrictEqual(yield* joined.core.listLeagues, [
        { league_id: "4", name: "League 4", detail: "1,234 of 8 · Seven", url: "https://fantasy.premierleague.com/leagues/4/standings/c", public: false },
        { league_id: "5", name: "League 5", detail: "1st · head-to-head · Seven", url: "https://fantasy.premierleague.com/leagues/5/standings/h", public: false },
      ])
      assert.strictEqual((yield* (yield* open({})).core.teams("1").pipe(Effect.flip)).detail, "The fake holds no entry.")
    }))

  it.effect("finds nobody for a name shorter than two letters, without reading a single player", () =>
    Effect.gen(function* () {
      const provider = yield* open({ players: Effect.die("read") })
      const port = Option.getOrThrow(provider.ports.PlayerSearchProvider)

      assert.deepStrictEqual(yield* port.searchPlayers("1", " a "), [])
    }))

  it.effect("finds a player by his short name where the catalog has no full one, and names him by it", () =>
    Effect.gen(function* () {
      const provider = yield* open({
        gameweeks: Effect.succeed(SEASON),
        upcomingGameweek: Effect.succeed(SEASON[1]!),
        players: Effect.succeed(catalog(player({ id: 1, name: "Rodri", fullName: "", position: "MID", team: "MCI", cost: 65 }))),
      })
      const found = yield* Option.getOrThrow(provider.ports.PlayerSearchProvider).searchPlayers("1", "rod")

      assert.deepStrictEqual(found, [{ player_id: "1", name: "Rodri", detail: "MID · MCI · £6.5m" }])
    }))

  it.effect("counts free transfers and the chips left, every transfer free while a Wildcard is played", () =>
    Effect.gen(function* () {
      const wildcard = { name: "wildcard", startEvent: 2, stopEvent: 19 }
      const budget = (played: ReadonlyArray<Fpl.ChipPlay>) =>
        Effect.flatMap(
          open({
            upcomingGameweek: Effect.succeed(gameweek(3, "2026-08-29T10:00:00Z")),
            chips: Effect.succeed([wildcard, { name: "bboost", startEvent: 2, stopEvent: 19 }]),
            chipsPlayed: () => Effect.succeed(played),
            history: () => Effect.succeed([{ event: 1, points: 50, transfersMade: 0, transfersCost: 0 }, { event: 2, points: 50, transfersMade: 0, transfersCost: 0 }]),
          }),
          (provider) => Option.getOrThrow(provider.ports.MoveBudgetProvider).moveBudget("1"),
        )
      const spending = yield* budget([{ name: "wildcard", event: 3 }])
      const saving = yield* budget([{ name: "wildcard", event: 2 }, { name: "bboost", event: 2 }])
      const blind = yield* Effect.flatMap(
        open({ upcomingGameweek: Effect.succeed(gameweek(3, "2026-08-29T10:00:00Z")), chips: Effect.fail(new FplError({ detail: "down" })) }),
        (provider) => Option.getOrThrow(provider.ports.MoveBudgetProvider).moveBudget("1"),
      )

      assert.deepStrictEqual(spending.map((b) => b.label), ["Wildcard: unlimited FT", "Chips: Bench Boost"])
      assert.deepStrictEqual(saving.map((b) => b.label), ["1 FT, next −4"])
      assert.deepStrictEqual(blind.map((b) => b.label), ["1 FT, next −4"])
    }))

  it.effect("leaves a market page's gameweek unsaid where no fixture is published for it", () =>
    Effect.gen(function* () {
      const provider = yield* open({
        currentGameweek: Effect.succeed(Option.some(gameweek(2, "2026-08-22T10:00:00Z", { isCurrent: true }))),
        upcomingGameweek: Effect.succeed(gameweek(3, "2026-08-29T10:00:00Z")),
        squad: () => Effect.succeed({ gameweek: 2, picks: [], bank: 0, value: 0, transfersMade: 0, transfersCost: 0, pointsOnBench: 0, activeChip: "", automaticSubs: [] }),
        players: Effect.succeed(catalog(player({ id: 1 }))),
      })
      const page = yield* provider.core.freeAgents("1", { sort: "", descending: true, offset: 0, limit: 50, position: "", club: "", search: "", view: "", pickup: null, ids: [] })

      assert.deepStrictEqual(page.players.map((card) => [card.player_id, card.this_week]), [["1", null]])
    }))
})

describe("the Premier League's drawer and weeks ahead", () => {
  const SQUAD = squad([pick(1, 1)])
  const open = (data: Parameters<typeof source>[0], pregame = log(null).pregame) =>
    PremierLeague.make(7, pregame).pipe(Effect.provide(game(data)))

  it.effect("opens a player by his element id, keeping the xP, and refuses an id nobody has", () =>
    at(
      "2026-08-20T00:00:00Z",
      Effect.gen(function* () {
        const kept = log(null)
        const provider = yield* open(
          {
            gameweeks: Effect.succeed(SEASON),
            upcomingGameweek: Effect.succeed(SEASON[1]!),
            players: Effect.succeed(catalog(player({ id: 1, expectedPoints: 3 }))),
          },
          kept.pregame,
        )
        const opened = yield* provider.core.player("1", "1")
        const missing = yield* Effect.flip(provider.core.player("1", "2"))
        const garbled = yield* Effect.flip(provider.core.player("1", "x"))

        assert.strictEqual(opened.player_id, "1")
        assert.deepStrictEqual(kept.keeps.map(([, week]) => week), [2])
        assert.strictEqual(missing.detail, "Not in the league: 2. Use the full name as the platform shows it.")
        assert.strictEqual(garbled.code, "not_found")
      }),
    ))

  it.effect("reads a squad's weeks ahead, none once the season is over, and refuses a team that is no entry", () =>
    Effect.gen(function* () {
      const playing = {
        currentGameweek: Effect.succeed(Option.some(SEASON[0]!)),
        players: Effect.succeed(catalog(player({ id: 1, team: "ARS" }))),
        squad: () => Effect.succeed(SQUAD),
        upcomingGameweek: Effect.succeed(SEASON[1]!),
        seasonFixtures: Effect.succeed([fixture(2, "LIV", "CHE")]),
      }
      const port = (data: Parameters<typeof source>[0]) => Effect.map(open(data), (provider) => Option.getOrThrow(provider.ports.OutlookProvider))
      const ahead = yield* (yield* port({ ...playing, gameweeks: Effect.succeed(SEASON) })).weeksAhead("1", "")
      const over = yield* (yield* port({ ...playing, gameweeks: Effect.succeed([SEASON[0]!]) })).weeksAhead("1", "9")
      const empty = yield* (yield* port({ ...playing, gameweeks: Effect.succeed([]) })).weeksAhead("1", "")
      const refused = yield* Effect.flip((yield* port(playing)).weeksAhead("1", "abc"))

      assert.deepStrictEqual(ahead.run_weeks, [2])
      assert.deepStrictEqual(ahead.runs.map((run) => run.flags), [["blank GW2"]])
      assert.deepStrictEqual([over.run_weeks, empty.run_weeks], [[], []])
      assert.strictEqual(refused.detail, "No team abc in this league.")
    }))
})
