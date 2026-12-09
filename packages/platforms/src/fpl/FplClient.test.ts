import { assert, describe, it } from "@effect/vitest"
import { Clock, DateTime, Effect, Layer, Option } from "effect"
import { FetchHttpClient } from "effect/http"
import { holding } from "../support/Caches"
import { NO_WAIT, RetryPolicy } from "../Retry"
import { FplCache, FplClient, trimFixtures, trimLive, trimSummary } from "./FplClient"
import * as Fpl from "./Types"

/** A cache holding `entries` (every one fresh), and FPL answering `answer` for anything else. */
const client = (entries: Record<string, unknown>, answer: (url: string) => Response = () => new Response("", { status: 599 })) => {
  const asked: Array<string> = []
  const fetch = async (input: string | URL | Request) => {
    const url = new Request(input).url
    asked.push(url)
    return answer(url)
  }
  const layer = FplClient.layer.pipe(
    Layer.provide(Layer.succeed(FplCache, holding(entries))),
    Layer.provide(FetchHttpClient.layer),
    Layer.provide(Layer.succeed(FetchHttpClient.Fetch, fetch)),
    Layer.provide(Layer.succeed(RetryPolicy, NO_WAIT)),
  )
  return { asked, layer }
}

const read = <A, E>(entries: Record<string, unknown>, use: (fpl: FplClient["Service"]) => Effect.Effect<A, E>) =>
  FplClient.use(use).pipe(Effect.provide(client(entries).layer))

const TEAMS = [
  { id: 1, short_name: "ARS", name: "Arsenal", code: 3 },
  { id: 2, short_name: "LIV", name: "Liverpool", code: null },
]

const EVENTS = [
  { id: 1, name: "Gameweek 1", deadline_time: "2026-08-15T17:30:00Z", finished: true, average_entry_score: 55 },
  { id: 2, name: null, deadline_time: "2026-08-22T10:00:00Z", is_current: true },
  { id: 3, deadline_time: "2026-08-29T10:00:00Z" },
]

const element = (fields: Record<string, unknown> = {}) => ({ id: 7, web_name: "Saka", first_name: "Bukayo", second_name: "Saka", team: 1, element_type: 3, ...fields })

const bootstrap = (fields: Record<string, unknown> = {}) => ({ teams: TEAMS, events: EVENTS, elements: [element()], ...fields })

/** At a moment between two deadlines, so the next one is still open. */
const at = (iso: string) => Layer.succeed(Clock.Clock, {
  currentTimeMillisUnsafe: () => DateTime.toEpochMillis(DateTime.makeUnsafe(iso)),
  currentTimeMillis: Effect.sync(() => DateTime.toEpochMillis(DateTime.makeUnsafe(iso))),
  currentTimeNanosUnsafe: () => BigInt(DateTime.toEpochMillis(DateTime.makeUnsafe(iso))) * 1_000_000n,
  currentTimeNanos: Effect.sync(() => BigInt(DateTime.toEpochMillis(DateTime.makeUnsafe(iso))) * 1_000_000n),
  monotonicTimeNanosUnsafe: () => 0n,
  monotonicTimeNanos: Effect.succeed(0n),
  sleep: () => Effect.void,
})

describe("FplClient", () => {
  it.effect("reads an entry's classic leagues, then its head-to-head ones, as Python's client does", () =>
    Effect.gen(function* () {
      const entry = yield* read(
        {
          entry_7: {
            id: 7,
            name: "Seven",
            player_first_name: "Ann",
            player_last_name: null,
            summary_overall_rank: 12,
            leagues: {
              classic: [{ id: 1, league_type: "s", entry_rank: 4, rank_count: 100 }, { id: null }, { id: 2, name: "Two", league_type: "x" }],
              h2h: [{ id: 3, league_type: "x", rank_count: null }],
            },
          },
        },
        (fpl) => fpl.entry(7),
      )

      assert.deepStrictEqual(entry, {
        entryId: 7,
        name: "Seven",
        manager: "Ann",
        overallPoints: 0,
        overallRank: 12,
        currentEvent: 0,
        leagues: [
          { id: 1, name: "1", rank: 4, rankCount: 100, isPrivate: false, isH2h: false },
          { id: 2, name: "Two", rank: 0, rankCount: null, isPrivate: true, isH2h: false },
          { id: 3, name: "3", rank: 0, rankCount: null, isPrivate: true, isH2h: true },
        ],
      })
    }))

  it.effect("names an entry FPL has nothing for, and one with no leagues listed is in none", () =>
    Effect.gen(function* () {
      const missing = yield* Effect.flip(read({ entry_7: { detail: "Not found." } }, (fpl) => fpl.entry(7)))
      const bare = yield* read({ entry_8: { id: 8, leagues: null } }, (fpl) => fpl.entry(8))

      assert.strictEqual(missing.detail, "No FPL entry with id 7.")
      assert.strictEqual(missing.code, "platform_error")
      assert.deepStrictEqual([bare.name, bare.leagues], ["Entry 8", []])
    }))

  it.effect("reads players with Python's coercions: quoted numbers, nulls as nought, and nought as no rank", () =>
    Effect.gen(function* () {
      const catalog = yield* read(
        {
          bootstrap: bootstrap({
            elements: [
              element({
                now_cost: 75,
                cost_change_start: 5,
                form: "5.5",
                ep_next: "",
                selected_by_percent: "abc",
                chance_of_playing_next_round: 75,
                penalties_order: 0,
                corners_and_indirect_freekicks_order: "2",
                direct_freekicks_order: true,
                news: "Knee injury",
                news_added: "2026-08-20T09:00:00Z",
                price_change_locked_until: "not a time",
                price_change_projections: [{ offset: 1, projected_percent: 50 }, { offset: 0, projected_percent: "12.5" }],
                status: null,
              }),
              { id: 8, team: 2, element_type: 9, web_name: null, first_name: null },
            ],
          }),
        },
        (fpl) => fpl.players,
      )
      const saka = catalog.get(7)!
      const other = catalog.get(8)!

      assert.deepStrictEqual(
        [saka.name, saka.fullName, saka.team, saka.position, saka.cost, saka.startCost, saka.form, saka.expectedPoints, saka.selectedBy],
        ["Saka", "Bukayo Saka", "ARS", "MID", 75, 70, 5.5, 0, 0],
      )
      assert.deepStrictEqual([saka.penaltiesOrder, saka.cornersOrder, saka.freekicksOrder], [null, 2, 1])
      assert.deepStrictEqual([saka.status, saka.chanceOfPlaying, saka.priceTonight, saka.priceLockedUntil], ["a", 75, 12.5, null])
      assert.strictEqual(DateTime.formatIso(saka.newsAdded!), "2026-08-20T09:00:00.000Z")
      assert.strictEqual(Fpl.availability(saka), "doubt 75%")
      assert.deepStrictEqual([other.name, other.fullName, other.position, other.startCost, other.priceTonight], ["8", "", "", null, null])
    }))

  it.effect("refuses a player whose club the catalog does not list", () =>
    Effect.gen(function* () {
      const error = yield* Effect.flip(read({ bootstrap: bootstrap({ elements: [element({ team: 99 })] }) }, (fpl) => fpl.players))

      assert.strictEqual(error.detail, "FPL named a club it does not list: 99.")
    }))

  it.effect("refuses a catalog with no players in it, and one in a shape it does not read", () =>
    Effect.gen(function* () {
      const empty = yield* Effect.flip(read({ bootstrap: { events: [], elements: [] } }, (fpl) => fpl.gameweeks))
      const shapeless = yield* Effect.flip(read({ bootstrap: { teams: "none", events: [], elements: [{}] } }, (fpl) => fpl.gameweeks))
      const undated = yield* Effect.flip(read({ bootstrap: bootstrap({ events: [{ id: 1, deadline_time: "soon" }] }) }, (fpl) => fpl.gameweeks))

      assert.strictEqual(empty.detail, "FPL returned no player data.")
      assert.include(shapeless.detail, "FPL answered bootstrap in a shape this client does not read")
      assert.include(undated.detail, "soon")
    }))

  it.effect("reads the gameweeks, the clubs and the chips off the one bootstrap, fetched once", () =>
    Effect.gen(function* () {
      const fpl = client({}, () =>
        Response.json(bootstrap({ chips: [{ name: "wildcard", start_event: 2, stop_event: 19 }, { name: "" }, { name: "3xc" }] })),
      )
      const [gameweeks, clubs, chips, current] = yield* FplClient.use((c) => Effect.all([c.gameweeks, c.clubs, c.chips, c.currentGameweek])).pipe(
        Effect.provide(fpl.layer),
      )

      assert.deepStrictEqual(gameweeks.map((g) => [g.id, g.name, g.isCurrent, g.finished, g.averageScore]), [
        [1, "Gameweek 1", false, true, 55],
        [2, "Gameweek 2", true, false, 0],
        [3, "Gameweek 3", false, false, 0],
      ])
      assert.deepStrictEqual([...clubs.values()], [
        { shortName: "ARS", name: "Arsenal", code: 3 },
        { shortName: "LIV", name: "Liverpool", code: 0 },
      ])
      assert.deepStrictEqual(chips, [
        { name: "wildcard", startEvent: 2, stopEvent: 19 },
        { name: "3xc", startEvent: 0, stopEvent: 0 },
      ])
      assert.deepStrictEqual(Option.map(current, (g) => g.id), Option.some(2))
      assert.deepStrictEqual(fpl.asked, ["https://fantasy.premierleague.com/api/bootstrap-static/"])
    }))

  it.effect("names the gameweek still open by its deadline, and the last once none is ahead", () =>
    Effect.gen(function* () {
      const upcoming = (iso: string) => read({ bootstrap: bootstrap() }, (fpl) => fpl.upcomingGameweek).pipe(Effect.provide(at(iso)))

      assert.strictEqual((yield* upcoming("2026-08-21T00:00:00Z")).id, 2)
      assert.strictEqual((yield* upcoming("2027-01-01T00:00:00Z")).id, 3)
      const none = yield* Effect.flip(read({ bootstrap: bootstrap({ events: [] }) }, (fpl) => fpl.upcomingGameweek))
      assert.strictEqual(none.detail, "FPL lists no gameweeks.")
    }))

  it.effect("reads a squad's picks, its money and the substitutions made, and refuses one with none", () =>
    Effect.gen(function* () {
      const squad = yield* read(
        {
          picks_7_3: {
            picks: [{ element: 1, position: 1, multiplier: 2, is_captain: true }, { element: 2, position: 12, multiplier: 0 }],
            entry_history: { bank: 5, value: 1000, event_transfers: 1, event_transfers_cost: 4, points_on_bench: 6 },
            active_chip: null,
            automatic_subs: [{ element_in: 2, element_out: 1 }, { element_in: null, element_out: 3 }],
          },
        },
        (fpl) => fpl.squad(7, 3),
      )
      const none = yield* Effect.flip(read({ picks_7_4: { picks: [] } }, (fpl) => fpl.squad(7, 4)))

      assert.deepStrictEqual(squad.picks.map((p) => [p.element, p.position, p.multiplier, p.isCaptain, p.isViceCaptain]), [
        [1, 1, 2, true, false],
        [2, 12, 0, false, false],
      ])
      assert.deepStrictEqual([squad.bank, squad.value, squad.transfersMade, squad.transfersCost, squad.pointsOnBench, squad.activeChip], [5, 1000, 1, 4, 6, ""])
      assert.deepStrictEqual(squad.automaticSubs, [[2, 1]])
      assert.strictEqual(Fpl.isStarting(squad.picks[1]!), false)
      assert.strictEqual(none.detail, "No FPL squad for entry 7 in gameweek 4.")
    }))

  it.effect("reads a manager's history, chips and transfers, leaving out rows with nothing to read", () =>
    Effect.gen(function* () {
      const [history, chips, transfers, empty] = yield* read(
        {
          history_7: {
            current: [{ event: 1, points: 50, event_transfers: 0 }, { event: null }],
            chips: [{ name: "wildcard", event: 3 }, { name: null, event: 4 }],
          },
          history_8: null,
          transfers_7: [
            { element_in: 1, element_in_cost: 55, element_out: 2, event: 3, time: "2026-08-25T10:00:00Z" },
            { element_in: 1, element_out: 2, event: 3, time: null },
          ],
        },
        (fpl) => Effect.all([fpl.history(7), fpl.chipsPlayed(7), fpl.transfers(7), fpl.history(8)]),
      )
      const untimed = yield* Effect.flip(read({ transfers_9: [{ element_in: 1, element_out: 2, event: 3, time: "later" }] }, (fpl) => fpl.transfers(9)))

      assert.deepStrictEqual(history, [{ event: 1, points: 50, transfersMade: 0, transfersCost: 0 }])
      assert.deepStrictEqual(chips, [{ name: "wildcard", event: 3 }])
      assert.deepStrictEqual(transfers.map((t) => [t.elementIn, t.elementInCost, t.elementOut, t.event]), [[1, 55, 2, 3]])
      assert.deepStrictEqual(empty, [])
      assert.include(untimed.detail, "later")
    }))

  it.effect("reads a table in either format, missing fields as Python reads them", () =>
    Effect.gen(function* () {
      const [h2h, classic, none] = yield* read(
        {
          "standings_leagues-h2h_3": {
            standings: { results: [{ entry: 5, entry_name: "Five", player_name: "Ann", rank: 1, total: 9, matches_played: 3, matches_won: 2, matches_drawn: 1 }] },
          },
          "standings_leagues-classic_2": { standings: { results: [{ entry: null }] } },
          "standings_leagues-classic_4": null,
        },
        (fpl) => Effect.all([fpl.standings(3, true), fpl.standings(2, false), fpl.standings(4, false)]),
      )

      assert.deepStrictEqual(h2h[0], { rank: 1, entry: 5, entryName: "Five", manager: "Ann", total: 9, played: 3, won: 2, drawn: 1, lost: 0, pointsFor: 0 })
      assert.strictEqual(Fpl.record(h2h[0]!), "2W 1D 0L")
      assert.strictEqual(Fpl.record(classic[0]!), "")
      assert.deepStrictEqual(none, [])
    }))

  it.effect("reads a tie from the entry's own side, whichever slot FPL put it in", () =>
    Effect.gen(function* () {
      const match = { event: 3, entry_1_entry: 9, entry_1_name: null, entry_1_points: 40, entry_2_entry: 7, entry_2_points: 55 }
      const [week, season, alone] = yield* read(
        {
          h2h_1_3: { results: [{ entry_1_entry: 8, entry_2_entry: 6 }, match] },
          h2h_season_1: { results: [match, { ...match, event: null }, { event: 4, entry_1_entry: 7, entry_2_entry: null }] },
          h2h_1_4: null,
        },
        (fpl) => Effect.all([fpl.h2hMatch(1, 7, 3), fpl.h2hSeason(1, 7), fpl.h2hMatch(1, 7, 4)]),
      )

      assert.deepStrictEqual(week, Option.some({ opponentEntry: 9, opponentName: "Opponent", myPoints: 55, opponentPoints: 40 }))
      assert.deepStrictEqual([...season.keys()], [3])
      assert.deepStrictEqual(alone, Option.none())
    }))

  it.effect("reads fixtures, a match over once provisionally finished, and refuses a club it does not list", () =>
    Effect.gen(function* () {
      const fixture = { event: 3, team_h: 1, team_a: 2, team_h_difficulty: 2, team_a_difficulty: 4, kickoff_time: "2026-08-29T14:00:00Z", started: true, finished_provisional: true, team_h_score: 2, team_a_score: null }
      const [week, season] = yield* read(
        { bootstrap: bootstrap(), fixtures_3: [fixture], fixtures_season: [{ ...fixture, event: null, kickoff_time: null }] },
        (fpl) => Effect.all([fpl.fixtures(3), fpl.seasonFixtures]),
      )
      const stray = yield* Effect.flip(read({ bootstrap: bootstrap(), fixtures_4: [{ team_h: 1, team_a: "x" }] }, (fpl) => fpl.fixtures(4)))
      const late = yield* Effect.flip(read({ bootstrap: bootstrap(), fixtures_5: [{ team_h: 1, team_a: 2, kickoff_time: "tbc" }] }, (fpl) => fpl.fixtures(5)))

      const [match] = week
      assert.deepStrictEqual([match!.home, match!.away, match!.finished, match!.homeScore, match!.awayScore], ["ARS", "LIV", true, 2, 0])
      assert.deepStrictEqual(Fpl.opponentOf(match!, "LIV"), { club: "ARS", difficulty: 4, home: false, started: true, finished: true, kickoff: match!.kickoff })
      assert.strictEqual(Fpl.opponentOf(match!, "CHE"), null)
      assert.deepStrictEqual([season[0]!.event, season[0]!.kickoff], [null, null])
      assert.include(stray.detail, "does not list")
      assert.include(late.detail, "tbc")
    }))

  it.effect("reads the live feed and the results of gameweeks over, defensive points from each match", () =>
    Effect.gen(function* () {
      const feed = {
        elements: [
          {
            id: 1,
            stats: { total_points: 8, minutes: 90, bonus: 2, expected_goal_involvements: "0.45", starts: 1 },
            explain: [{ stats: [{ identifier: "defensive_contribution", points: 2 }, { identifier: "goals_scored", points: 5 }] }, { stats: null }],
          },
          { id: null },
          { id: 2 },
        ],
      }
      const [live, results] = yield* read({ live_3: feed, results_v3_1: feed, results_v3_2: null }, (fpl) => Effect.all([fpl.live(3), fpl.results([1, 2])]))

      assert.deepStrictEqual(live.get(1), { points: 8, minutes: 90, matches: 2, bonus: 2, involvements: 0.45, starts: 1, defending: 2 })
      assert.deepStrictEqual(live.get(2), Fpl.liveStat({ points: 0, minutes: 0 }))
      assert.isFalse(Fpl.hasPlayed(live.get(2)!))
      assert.deepStrictEqual([...results.keys()], [1, 2])
      assert.strictEqual(results.get(2)!.size, 0)
    }))

  it.effect("refuses results with a gameweek missing, naming every one", () =>
    Effect.gen(function* () {
      const fpl = client({ results_v3_1: { elements: [] } }, () => new Response("", { status: 404 }))
      const error = yield* FplClient.use((c) => c.results([3, 1, 2])).pipe(Effect.provide(fpl.layer), Effect.flip)

      assert.strictEqual(error.detail, "FPL results would not load for GW2, GW3.")
    }))

  it.effect("reads players' pages, settled ones kept under the last gameweek over, and says which would not load", () =>
    Effect.gen(function* () {
      const page = {
        history: [
          { round: 2, opponent_team: 2, was_home: true, total_points: 6, minutes: 90, expected_goals: "0.30" },
          { round: null },
        ],
        history_past: [{ season_name: "2025/26", total_points: 120, starts: 30, start_cost: 70, end_cost: 75 }, {}],
      }
      const fpl = client({ bootstrap: bootstrap(), player_summary_7_gw3: page }, () => new Response("", { status: 404 }))
      const batch = yield* FplClient.use((c) => c.playerSummaries([7, 8, 7], 3)).pipe(Effect.provide(fpl.layer))

      const summary = batch.values.get(7)!
      assert.deepStrictEqual(summary.games.map((g) => [g.event, g.opponent, g.home, g.points, g.expectedGoals]), [[2, "LIV", true, 6, 0.3]])
      assert.deepStrictEqual(summary.past.map((s) => [s.season, s.totalPoints, Fpl.pastPointsPerGame(s)]), [
        ["2025/26", 120, 4],
        ["", 0, 0],
      ])
      assert.deepStrictEqual([...batch.failures.keys()], [8])
      assert.deepStrictEqual(fpl.asked, ["https://fantasy.premierleague.com/api/element-summary/8/"])

      const stray = yield* Effect.flip(
        read({ bootstrap: bootstrap(), player_summary_7: { history: [{ round: 1, opponent_team: 9 }] } }, (c) => c.playerSummaries([7])),
      )
      assert.strictEqual(stray.detail, "FPL named a club it does not list: 9.")
    }))

  it.effect("trims what it keeps of a live feed, the season's fixtures and a player's page to what it reads", () =>
    Effect.sync(() => {
      assert.deepStrictEqual(trimLive({ elements: [{ id: 1, stats: { minutes: 90, influence: "9" }, explain: [{ stats: [{ identifier: "saves" }] }] }] }), {
        elements: [{ id: 1, stats: { total_points: null, minutes: 90, bonus: null, expected_goal_involvements: null, starts: null }, explain: [{ stats: [] }] }],
      })
      assert.deepStrictEqual(trimLive(null), { elements: [] })
      assert.deepStrictEqual(trimLive({ elements: [null] }), {
        elements: [{ id: null, stats: { total_points: null, minutes: null, bonus: null, expected_goal_involvements: null, starts: null }, explain: [] }],
      })
      assert.deepStrictEqual((trimFixtures([{ event: 1, stats: [1] }, "x"]) as ReadonlyArray<Record<string, unknown>>)[0]!["stats"], undefined)
      assert.deepStrictEqual(trimFixtures(null), [])
      assert.deepStrictEqual(trimSummary({ history: [{ round: 1, fixture: 9 }], fixtures: [1] }), {
        history: [{ round: 1, opponent_team: null, was_home: null, total_points: null, minutes: null, goals_scored: null, assists: null, clean_sheets: null, goals_conceded: null, saves: null, bonus: null, defensive_contribution: null, expected_goals: null, expected_assists: null }],
        history_past: [],
      })
      assert.deepStrictEqual(trimSummary(null), { history: [], history_past: [] })
    }))

  it.effect("goes to FPL for what is not cached, and tells a game that is down from a request that failed", () =>
    Effect.gen(function* () {
      const fpl = client({}, () => Response.json({ standings: { results: [] } }))
      yield* FplClient.use((c) => c.standings(4, false)).pipe(Effect.provide(fpl.layer))
      const down = client({}, () => new Response("", { status: 503 }))
      const unavailable = yield* FplClient.use((c) => c.entry(7)).pipe(Effect.provide(down.layer), Effect.flip)

      assert.deepStrictEqual(fpl.asked, ["https://fantasy.premierleague.com/api/leagues-classic/4/standings/"])
      assert.strictEqual(unavailable.code, "platform_unavailable")
      assert.include(unavailable.detail, "it answered 503")
      assert.strictEqual(down.asked.length, 3)
    }))

  it.effect("reads whatever FPL leaves out or sends oddly as Python's client reads it: nought, empty, or none", () =>
    Effect.gen(function* () {
      const [players, chips, squad, chipsPlayed, transfers, tie, fixtures, summaries, upcoming] = yield* read(
        {
          bootstrap: bootstrap({
            chips: null,
            elements: [element({ total_points: true, form: true, minutes: "lots", now_cost: "55" })],
            events: [{ id: 2, deadline_time: "2020-01-01T00:00:00Z" }, { id: 1, deadline_time: "2020-01-08T00:00:00Z" }],
          }),
          picks_7_1: { picks: [{ element: 1 }] },
          history_7: { current: null },
          transfers_7: null,
          h2h_1_1: { results: null },
          fixtures_1: null,
          player_summary_1: {},
        },
        (fpl) =>
          Effect.all([
            fpl.players,
            fpl.chips,
            fpl.squad(7, 1),
            fpl.chipsPlayed(7),
            fpl.transfers(7),
            fpl.h2hMatch(1, 7, 1),
            fpl.fixtures(1),
            fpl.playerSummaries([1]),
            fpl.upcomingGameweek,
          ]),
      )
      const saka = players.get(7)!
      const unnamed = yield* Effect.flip(read({ bootstrap: bootstrap({ elements: [element({ team: null })] }) }, (fpl) => fpl.players))

      assert.deepStrictEqual([saka.totalPoints, saka.form, saka.minutes, saka.cost], [1, 1, 0, 55])
      assert.deepStrictEqual(chips, [])
      assert.deepStrictEqual([squad.picks[0]?.position, squad.bank, squad.automaticSubs], [0, 0, []])
      assert.deepStrictEqual([chipsPlayed, transfers, tie, fixtures], [[], [], Option.none(), []])
      assert.deepStrictEqual(summaries.values.get(1), { games: [], past: [] })
      assert.strictEqual(upcoming.id, 2)
      assert.strictEqual(unnamed.detail, "FPL named a club it does not list: null.")
    }))

  it("formats money as the game does and names chips as managers do", () => {
    assert.strictEqual(Fpl.asMillions(105), "£10.5m")
    assert.strictEqual(Fpl.chipLabel("bboost"), "Bench Boost")
    assert.strictEqual(Fpl.chipLabel("3xc"), "Triple Captain")
    assert.strictEqual(Fpl.chipLabel("new chip"), "New Chip")
    assert.isTrue(Fpl.covers({ name: "x", startEvent: 2, stopEvent: 19 }, 19))
    assert.isFalse(Fpl.covers({ name: "x", startEvent: 2, stopEvent: 19 }, 20))
  })
})
