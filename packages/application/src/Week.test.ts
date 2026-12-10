import { assert, describe, it } from "@effect/vitest"
import {
  type Action,
  Details,
  type Failure,
  type KeptForecast,
  type LoggedMove,
  Make,
  NotFoundError,
  Order,
  type PlannedMove,
  type Provider,
  Shapes,
  Simulation,
  type Summary,
} from "@fo/domain"
import { DateTime, Effect, Option } from "effect"
import { TestClock } from "effect/testing"
import * as Lists from "./Lists"
import * as Logs from "./Logs"
import * as Marks from "./Marks"
import * as Plans from "./Plans"
import { memory } from "./support/Stores"
import * as Week from "./Week"

const NOW = "2026-12-10T08:00:00Z"

const at = <A, E, R>(effect: Effect.Effect<A, E, R>, iso = NOW) =>
  Effect.gen(function* () {
    yield* TestClock.setTime(DateTime.toEpochMillis(DateTime.makeUnsafe(iso)))
    return yield* effect
  })

const item = (fields: Partial<Action> & Pick<Action, "title">) => Make.action({ kind: "lineup", urgency: "soon", reason: "Why.", ...fields })

const role = (back = false, teammates = ["Ann"]) =>
  Make.roleDependence({
    direction: "boosted",
    teammates: teammates.map((name) => Make.roleTeammate({ name })),
    back,
    measure: "pts",
    label: "Without Ann",
    figures: "6.1 a game",
  })

const drawer = (id: string, fields: Partial<ReturnType<typeof Details.playerDetail>> = {}) =>
  Details.playerDetail({ player_id: id, name: `Player ${id}`, position: "MID", ...fields })

describe("the manager's decisions on the to-do list", () => {
  const now = DateTime.makeUnsafe(NOW)

  it("hides an item snoozed past now, or dismissed as it reads, and brings back one that changed", () => {
    assert.strictEqual(Marks.mark("f", { key: "a", snoozed_until: "2026-12-11T00:00:00Z" }, now).hidden, "snoozed")
    assert.strictEqual(Marks.mark("f", { key: "a", dismissed_as: "f" }, now).hidden, "dismissed")
    assert.deepStrictEqual(Marks.mark("g", { key: "a", dismissed_as: "f", snoozed_until: "2026-12-01T00:00:00Z" }, now), {
      hidden: null,
      snoozed_until: null,
      resurfaced: true,
    })
    assert.isFalse(Marks.mark("g", { key: "a" }, now).resurfaced)
  })

  it("marks only items with a key and a decision", () => {
    const keyed = item({ title: "A", key: "a" })
    const found = Marks.applyDecisions([keyed, item({ title: "B" })], { a: { key: "a", dismissed_as: keyed.fingerprint } }, now)
    assert.deepStrictEqual(found.map((a) => a.mark.hidden), ["dismissed", null])
  })

  it("carries the last verdict on each item, stale where it reads differently, overruled where it loses", () => {
    const kept = item({ title: "A", key: "a" })
    const losing = item({ title: "B", key: "b", win_change: -0.02 })
    const judged = Option.some({
      answer: { situation: "", focus: [], moves: [], strategy: "", headline: [], tasks: [
        { ...kept, verdict: { task: "1", decision: "AGREE" as const, reason: "Yes." } },
        { ...losing, verdict: { task: "2", decision: "AGREE" as const, reason: "Yes." }, fingerprint: "old" },
        { ...item({ title: "C", key: "" }), verdict: { task: "3", decision: "WAIT" as const, reason: "Hm." } },
      ] },
      inputs: "",
      answered_at: NOW,
    })
    const [first, second] = Marks.withVerdicts([kept, losing], judged)

    assert.strictEqual(first!.verdict?.decision, "AGREE")
    assert.isFalse(first!.stale)
    assert.strictEqual(second!.verdict?.decision, "OVERRULE")
    assert.strictEqual(second!.verdict?.reason, "The week's odds price it at -2.0% to win.")
    assert.isTrue(second!.stale)
    assert.deepStrictEqual(Marks.withVerdicts([kept], Option.none()), [kept])
    assert.isNull(Marks.overruled(kept, null))
  })
})

describe("the untouchables and the watched", () => {
  it.effect("reads marks per league, or per squad with those still kept per league", () =>
    Effect.gen(function* () {
      const { stores } = memory({ "untouchables:k:1": ["2", "3"], "untouchables:k:squad:9": ["1", "2"] })
      assert.deepStrictEqual(yield* Lists.untouchables(stores.untouchables, "k", "1"), ["2", "3"])
      assert.deepStrictEqual(yield* Lists.untouchables(stores.untouchables, "k", "1", "9"), ["1", "2", "3"])
    }))

  it.effect("adds each watched player nobody holds whose role opened, leaving out the moved and the unreadable", () =>
    Effect.gen(function* () {
      const { stores } = memory({ "watchlist:k:1": ["1", "2", "3", "4", "5"] })
      const player = (_league: string, id: string): Effect.Effect<ReturnType<typeof drawer>, Failure> =>
        id === "3"
          ? Effect.fail(new NotFoundError({ detail: "gone" }))
          : Effect.succeed(
              id === "1"
                ? drawer("1", { available: true, dependences: [role(true), role(false, ["Bo", "Al"])] })
                : drawer(id, { available: true, dependences: id === "5" ? [role()] : [] }),
            )
      const found = yield* Lists.watchedItems(stores.watchlists, "k", "1", player, "transfer", new Set(["2"]))

      assert.deepStrictEqual(found.map((a) => [a.key, a.kind, a.pickup]), [
        ["watch:1:Al:Bo", "transfer", "streamer"],
        ["watch:5:Ann", "transfer", "streamer"],
      ])
      assert.strictEqual(found[0]!.reason, "Streamer: watched, and his role is open while Bo and Al are out. Without Ann: 6.1 a game.")
      assert.include(found[1]!.reason, "while Ann is out")
    }))
})

const plan = (fields: Partial<PlannedMove> & Pick<PlannedMove, "move_id" | "day">): PlannedMove => ({
  drop_id: "",
  drop_name: "",
  add_id: "",
  add_name: "",
  returning: "",
  void: "",
  done: null,
  ...fields,
})

const card = (id: string) => Make.playerCard({ player_id: id, club: "ARS" })

const logged = (key: string, made_at: string | null): LoggedMove => ({
  key,
  kind: "transfer",
  title: key,
  reason: "",
  verdict: null,
  win_change: null,
  pickup: null,
  swings: [],
  into: [{ player_id: "1", name: "" }],
  out: [],
  suggested_at: "2026-12-01T00:00:00Z",
  made_at,
  week: null,
  outcome: [],
})

describe("moves planned for a later day", () => {
  const rosters = (roster: Effect.Effect<ReadonlyArray<ReturnType<typeof card>>, Failure>, made: ReadonlyArray<LoggedMove> = []): Plans.Rosters => ({
    roster: () => roster,
    player: (_league, id) =>
      id === "9" ? Effect.fail(new NotFoundError({ detail: "gone" })) : Effect.succeed(drawer(id, { owner: id === "8" ? "Rival" : "", available: id !== "8" })),
    made: () => Effect.succeed(made),
  })

  it("reads as the to-do list says them", () => {
    assert.strictEqual(Plans.dayLabel("2026-12-10"), "Thu 10 Dec")
    assert.strictEqual(Plans.title(plan({ move_id: "a", day: "2026-12-10", add_id: "5", drop_id: "6", drop_name: "Six" })), "Add 5, drop Six")
    assert.strictEqual(Plans.title(plan({ move_id: "a", day: "2026-12-10", drop_id: "6" })), "Drop 6")
    const due = Plans.action(plan({ move_id: "a", day: "2026-12-10", drop_id: "6", returning: "Ann" }), "waiver")
    assert.deepStrictEqual([due.key, due.player_id, due.drop, due.reason], ["plan:a", "6", "", "Planned for when Ann is back."])
  })

  it.effect("marks each done or void against the rosters and the log, and offers what is due today or tomorrow", () =>
    at(
      Effect.gen(function* () {
        const moves = [
          plan({ move_id: "late", day: "2026-12-20", add_id: "5" }),
          plan({ move_id: "logged", day: "2026-12-09", add_id: "5" }),
          plan({ move_id: "carried", day: "2026-12-10", add_id: "1" }),
          plan({ move_id: "gone", day: "2026-12-11", drop_id: "7", drop_name: "Seven" }),
          plan({ move_id: "held", day: "2026-12-11", add_id: "2", drop_id: "1" }),
          plan({ move_id: "rival", day: "2026-12-11", add_id: "8", drop_id: "1" }),
          plan({ move_id: "unread", day: "2026-12-11", add_id: "9", drop_id: "1" }),
          plan({ move_id: "untouchable", day: "2026-12-11", add_id: "5", drop_id: "3" }),
          plan({ move_id: "open", day: "2026-12-11", add_id: "5", drop_id: "1" }),
        ]
        const { stores } = memory({ "plans:k:1": moves })
        const engine = Plans.make(stores.plans, "k", () => Effect.succeed(["3"]), "waiver", rosters(Effect.succeed([card("1"), card("2"), card("3")]), [logged("plan:logged", "2026-12-09T20:00:00Z"), logged("start:x", null)]))
        const listed = yield* engine.listed("1")

        assert.deepStrictEqual(
          listed.moves.map((m) => [m.move_id, m.done, m.void]),
          [
            ["logged", "2026-12-09", ""],
            ["carried", "2026-12-10", ""],
            ["gone", null, "Seven is no longer on your roster."],
            ["held", null, "2 is on your roster already."],
            ["rival", null, "Player 8 is on Rival."],
            ["unread", null, ""],
            ["untouchable", null, ""],
            ["open", null, ""],
            ["late", null, ""],
          ],
        )
        assert.deepStrictEqual((yield* engine.due("1")).map((a) => a.key), ["plan:unread", "plan:open"])
      }),
    ))

  it.effect("voids nothing where the roster will not load, and lists nothing where nothing is planned", () =>
    at(
      Effect.gen(function* () {
        const { stores } = memory({ "plans:k:1": [plan({ move_id: "a", day: "2026-12-10", drop_id: "7" })] })
        const unread = Plans.make(stores.plans, "k", () => Effect.succeed([]), "waiver", rosters(Effect.fail(new NotFoundError({ detail: "no roster" }))))
        assert.deepStrictEqual((yield* unread.listed("1")).moves.map((m) => m.void), [""])
        assert.deepStrictEqual((yield* unread.listed("2")).moves, [])
      }),
    ))
})

describe("what a read of the week keeps", () => {
  const side = Shapes.side({
    name: "Mine",
    lineup: [Shapes.spot({ player_id: "1", player: "One", detail: "", value: "" })],
    bench: [Shapes.spot({ player_id: "2", player: "Two", detail: "", value: "" }), Shapes.spot({ player: "Empty", detail: "", value: "" })],
  })

  it("writes an instant as Pydantic does", () => {
    assert.strictEqual(Logs.wire(DateTime.makeUnsafe("2026-12-10T08:00:00Z")), "2026-12-10T08:00:00Z")
    assert.strictEqual(Logs.wire(DateTime.makeUnsafe("2026-12-10T08:00:00.120Z")), "2026-12-10T08:00:00.120000Z")
  })

  it.effect("dates each suggestion the roster now shows made, and keeps the rest pending from when first suggested", () =>
    at(
      Effect.gen(function* () {
        const { kept, stores } = memory({
          "moves:k:1": [logged("old", "2026-11-01T00:00:00Z"), { ...logged("start:1:3", null), kind: "lineup" as const }, { ...logged("transfer:9:2", null), into: [{ player_id: "9", name: "" }], out: [{ player_id: "2", name: "Two" }] }],
        })
        const actions = [
          item({ title: "Start Two", key: "start:2:1", player_id: "2", replaces: "1" }),
          item({ title: "Again", key: "transfer:9:2", kind: "transfer", player_id: "9", replaces: "2", players: [{ side: "in", player_id: "9", name: "Nine", position: "", team: "", held: "market", figures: [], as_of: null }] }),
          item({ title: "Add", key: "add", kind: "waiver", player_id: "4", drop: "2" }),
          item({ title: "Made", key: "made", player_id: "1" }),
          item({ title: "Chip", key: "chip", kind: "chip", player_id: "1" }),
        ]
        yield* Logs.observeMoves(stores.moves, "k", "1", actions, side, 15)
        const saved = kept.get("moves:k:1") as ReadonlyArray<LoggedMove>

        assert.deepStrictEqual(saved.map((m) => [m.key, m.made_at, m.week]), [
          ["old", "2026-11-01T00:00:00Z", null],
          ["start:1:3", NOW, 15],
          ["start:2:1", null, null],
          ["transfer:9:2", null, null],
          ["add", null, null],
        ])
        assert.strictEqual(saved[3]!.suggested_at, "2026-12-01T00:00:00Z")
        assert.deepStrictEqual(saved[4]!.out, [{ player_id: "2", name: "Two" }])
        assert.deepStrictEqual((yield* Logs.madeMoves(stores.moves, "k", "1")).map((m) => m.key), ["start:1:3", "old"])
      }),
    ))

  it.effect("logs a keep it may not make and goes on", () =>
    Effect.gen(function* () {
      const { stores } = memory({ "moves:k:1": [logged("x", null)] }, true)
      yield* Logs.observeMoves(stores.moves, "k", "1", [], side, null)
      yield* Logs.observeForecast(stores.forecasts, "k", "1", 15, forecastOf(0.5), false)
      assert.isTrue(true)
    }))

  it.effect("keeps a week's first final forecast once", () =>
    at(
      Effect.gen(function* () {
        const { kept, stores } = memory()
        yield* Logs.observeForecast(stores.forecasts, "k", "1", 15, { ...forecastOf(0.7), provisional: true }, false)
        assert.isFalse(kept.has("forecasts:k:1"))
        yield* Logs.observeForecast(stores.forecasts, "k", "1", 15, forecastOf(0.7), true)
        yield* Logs.observeForecast(stores.forecasts, "k", "1", 15, forecastOf(0.2), false)
        assert.deepStrictEqual(
          (kept.get("forecasts:k:1") as ReadonlyArray<KeptForecast>).map((f) => [f.week, f.win, f.begun, f.at]),
          [[15, 0.7, true, NOW]],
        )
      }),
    ))
})

function forecastOf(win: number): Simulation.Forecast {
  return { win, margin: { low: -1, median: 0, high: 1 }, simulations: 10, moves: {}, best_move: "", categories: {}, provisional: false, ranges: { "1": { floor: 1, median: 2, ceiling: 3, games: 1, unit: "" } } }
}

describe("the week as a manager reads it", () => {
  const SUMMARY: Summary = Shapes.summary({
    mine: Shapes.side({ name: "Mine", lineup: [Shapes.spot({ player_id: "1", player: "One", detail: "", value: "" })] }),
    opponent: Shapes.side({ name: "Theirs", lineup: [Shapes.spot({ player_id: "6", player: "Six", detail: "", value: "" })] }),
    actions: [item({ title: "Start Nine", key: "start:9", player_id: "9" })],
    categories: [{ name: "PTS", mine: "", theirs: "", lead: null, win: null }],
    weeks: { week: 15, current: 15, first: 1, last: 38 },
  })
  const matchup = Simulation.matchupInput({
    mine: [Simulation.outcomes({ player_id: "1", name: "One", projection: 5, samples: [2, 8] })],
    theirs: [Simulation.outcomes({ player_id: "6", name: "Six", projection: 4, samples: [1, 6] })],
    seed: 3,
  })
  const provider = (fields: { summary?: Summary; forecast?: Option.Option<Effect.Effect<Option.Option<Simulation.MatchupInput>, Failure>>; budget?: Option.Option<Effect.Effect<ReadonlyArray<ReturnType<typeof Make.moveBudget>>, Failure>>; freeAgents?: Provider["core"]["freeAgents"] }): Provider => ({
    core: {
      rosterMove: "transfer",
      summary: () => Effect.succeed(fields.summary ?? SUMMARY),
      listLeagues: Effect.succeed([]),
      teams: () => Effect.succeed([]),
      roster: () => Effect.succeed([card("1")]),
      rosterOf: () => Effect.succeed([]),
      schedule: () => Effect.die("unread"),
      freeAgents: fields.freeAgents ?? (() => Effect.die("unread")),
      player: (_league, id) => Effect.succeed(drawer(id, { available: true, dependences: [role()] })),
    },
    ports: {
      ForecastProvider: Option.map(fields.forecast ?? Option.some(Effect.succeed(Option.some(matchup))), (found) => ({ matchupInput: () => found, playedWeeks: () => Effect.succeed([]), playedMatchups: () => Effect.succeed([]) })),
      MoveBudgetProvider: Option.map(fields.budget ?? Option.none(), (found) => ({ moveBudget: () => found })),
      FreshnessProvider: Option.none(),
      PlayerSearchProvider: Option.none(),
      OutlookProvider: Option.none(),
      WeekBrowsingProvider: Option.none(),
      ScheduleGridProvider: Option.none(),
      UsageTrendProvider: Option.none(),
      MoveLogProvider: Option.none(),
      OutcomeProvider: Option.none(),
      SeasonResultsProvider: Option.none(),
      ProjectionHistoryProvider: Option.none(),
      MovePlanProvider: Option.none(),
    },
    elsewhere: new Set(),
    pricesPickups: false,
  })

  it.effect("ranks the list by the forecast, ranges each side, adds the watched and the plans due, and keeps both logs", () =>
    at(
      Effect.gen(function* () {
        const { kept, stores } = memory({
          "watchlist:k:1": ["4"],
          "plans:k:1": [plan({ move_id: "p", day: "2026-12-10", add_id: "5", drop_id: "1" })],
          "untouchables:k:squad:9": [],
        })
        const budget = Make.moveBudget({ kind: "transfers", amount: 1, hit: 4 })
        const view = yield* Week.make({ key: "k", stores, squad: () => "9" }, provider({ budget: Option.some(Effect.succeed([budget])) })).week("1")

        assert.isNotNull(view.forecast)
        assert.isNotNull(view.summary.contest)
        assert.deepStrictEqual(view.summary.budget, [budget])
        assert.isNotNull(view.summary.mine?.lineup[0]?.range)
        assert.deepStrictEqual(view.summary.actions?.map((a) => a.key), ["start:9", "watch:4:Ann", "plan:p"])
        assert.isTrue(kept.has("moves:k:1"))
        assert.isTrue(kept.has("forecasts:k:1"))
      }),
    ))

  it.effect("shows the week without a forecast or the moves left where either fails, and no list where there is none", () =>
    at(
      Effect.gen(function* () {
        const { stores } = memory()
        const down = Effect.fail(new NotFoundError({ detail: "down" }))
        const view = yield* Week.make({ key: "k", stores }, provider({
          summary: { ...SUMMARY, actions: null, mine: null },
          forecast: Option.some(down),
          budget: Option.some(down),
        })).week("1")
        const none = yield* Week.make({ key: "k", stores }, provider({ forecast: Option.none() })).week("1")

        assert.isNull(view.forecast)
        assert.deepStrictEqual(view.summary.budget, [])
        assert.isNull(view.summary.actions)
        assert.isNull(none.summary.contest)
      }),
    ))

  it.effect("ranks the wire by your needs: the to-do list's adds first, then the pool, filled past its edge", () =>
    at(
      Effect.gen(function* () {
        const { stores } = memory()
        const market = Array.from({ length: 150 }, (_, i) => card(String(i + 1)))
        const freeAgents = (_league: string, query: Order.PlayerQuery) =>
          Effect.succeed(
            Make.playerPage({
              players: (query.ids.length > 0 ? market.filter((c) => query.ids.includes(c.player_id)) : market).slice(query.offset, query.offset + query.limit),
              total: market.length,
              offset: query.offset,
              limit: query.limit,
            }),
          )
        const add = item({ title: "Add 140", key: "add:140", kind: "waiver", player_id: "140", pickup: "streamer" })
        const engine = Week.make({ key: "k", stores }, provider({ summary: { ...SUMMARY, actions: [add] }, forecast: Option.none(), freeAgents }))
        const first = yield* engine.byNeeds("1", Order.playerQuery({ sort: "needs", limit: 3 }))
        const edge = yield* engine.byNeeds("1", Order.playerQuery({ sort: "needs", offset: 99, limit: 4 }))
        const failing = Week.make({ key: "k", stores }, provider({ summary: SUMMARY, forecast: Option.some(Effect.fail(new NotFoundError({ detail: "x" }))), freeAgents }))
        const plain = yield* failing.byNeeds("1", Order.playerQuery({ sort: "needs", limit: 2, ids: ["5"] }))

        assert.deepStrictEqual(first.players.map((c) => c.player_id), ["140", "1", "2"])
        assert.deepStrictEqual(first.picks.map((a) => a.key), ["add:140"])
        assert.deepStrictEqual(edge.players.map((c) => c.player_id), ["99", "100", "101", "102"])
        assert.deepStrictEqual([plain.players.map((c) => c.player_id), plain.picks], [["5"], []])
      }),
    ))
})

describe("the marks a page lists", () => {
  it.effect("shows only untouchables still held, every one where the roster reads empty or fails, and the stars", () =>
    Effect.gen(function* () {
      const { stores } = memory({ "untouchables:k:1": ["1", "9"], "watchlist:k:1": ["4"] })
      const held = Effect.succeed(["1", "2"])
      assert.deepStrictEqual(yield* Lists.listedUntouchables(stores.untouchables, "k", "1", undefined, held), { player_ids: ["1"] })
      assert.deepStrictEqual(yield* Lists.listedUntouchables(stores.untouchables, "k", "1", undefined, Effect.succeed([])), { player_ids: ["1", "9"] })
      const failing = Effect.fail(new NotFoundError({ detail: "x" }))
      assert.deepStrictEqual(yield* Lists.listedUntouchables(stores.untouchables, "k", "1", undefined, failing), { player_ids: ["1", "9"] })
      assert.deepStrictEqual(yield* Lists.listedUntouchables(stores.untouchables, "k", "2", undefined, held), { player_ids: [] })
      assert.deepStrictEqual(yield* Lists.watchlist(stores.watchlists, "k", "1"), { player_ids: ["4"] })
    }))
})
