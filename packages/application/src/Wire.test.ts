import { type Failure, Make, Order, type Provider, PlatformError } from "@fo/domain"
import { assert, describe, it } from "@effect/vitest"
import { Effect, Option } from "effect"
import * as Wire from "./Wire"

const transfers = Make.moveBudget({ kind: "transfers", amount: 1, hit: 4 })

/** A provider whose market is one page, and whose moves left are `budget`. */
const provider = (budget: Option.Option<Effect.Effect<ReadonlyArray<typeof transfers>, Failure>>, pricesPickups = false): Provider => ({
  core: {
    rosterMove: "transfer",
    summary: () => Effect.die("unread"),
    listLeagues: Effect.succeed([]),
    teams: () => Effect.succeed([]),
    roster: () => Effect.succeed([]),
    rosterOf: () => Effect.succeed([]),
    schedule: () => Effect.die("unread"),
    freeAgents: (_league, query) => Effect.succeed(Make.playerPage({ players: [], total: 0, offset: query.offset, limit: query.limit })),
    player: () => Effect.die("no drawer"),
  },
  ports: {
    FreshnessProvider: Option.none(),
    PlayerSearchProvider: Option.none(),
    MoveBudgetProvider: Option.map(budget, (found) => ({ moveBudget: () => found })),
    OutlookProvider: Option.none(),
    WeekBrowsingProvider: Option.none(),
    ScheduleGridProvider: Option.none(),
    UsageTrendProvider: Option.none(),
    MoveLogProvider: Option.none(),
    ForecastProvider: Option.none(),
    OutcomeProvider: Option.none(),
    SeasonResultsProvider: Option.none(),
    ProjectionHistoryProvider: Option.none(),
    MovePlanProvider: Option.none(),
  },
  elsewhere: new Set(),
  pricesPickups,
})

describe("a page of the wire", () => {
  it.effect("carries what is left of the moves, none where the competition rations nothing", () =>
    Effect.gen(function* () {
      const rationed = yield* Wire.page(provider(Option.some(Effect.succeed([transfers]))), "1", Order.playerQuery())
      const free = yield* Wire.page(provider(Option.none()), "1", Order.playerQuery({ limit: 5 }))

      assert.deepStrictEqual(rationed.budget, [transfers])
      assert.deepStrictEqual([free.budget, free.limit], [[], 5])
    }))

  it.effect("shows the page without the moves left where they will not load", () =>
    Effect.gen(function* () {
      const page = yield* Wire.page(provider(Option.some(Effect.fail(new PlatformError({ detail: "down" })))), "1", Order.playerQuery())

      assert.deepStrictEqual(page.budget, [])
    }))

  it("answers neither a page ranked by needs nor one a simulation prices", () => {
    assert.isTrue(Wire.answers(provider(Option.none()), Order.playerQuery()))
    assert.isFalse(Wire.answers(provider(Option.none()), Order.playerQuery({ sort: Wire.NEEDS_SORT })))
    assert.isFalse(Wire.answers(provider(Option.none(), true), Order.playerQuery()))
  })
})
