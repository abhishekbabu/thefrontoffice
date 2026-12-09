import { assert, describe, it } from "@effect/vitest"
import { Make, type Holder, Trend, type UsageTrend } from "@fo/domain"
import { Effect } from "effect"
import { board, boosted } from "./Trends"

const up = Trend.opportunity("Min", 90, 40, { step: 15 })
const xgi = Trend.opportunity("xGI", 0.8, 0.2, { step: 0.1 })
const flat = Trend.opportunity("Min", 40, 40, { step: 15 })

const row = (id: string, held: Holder, measures = [up], reason: UsageTrend["reason"] = null): UsageTrend => ({
  ...Trend.trend({ player_id: id, name: id, held, games: 3, measures }),
  reason,
})

const split = (direction: "boosted" | "leans") =>
  Make.roleDependence({ direction, teammates: [], back: false, measure: "pts", label: direction, figures: "" })

describe("a league's board of usage trends", () => {
  it.effect("shows every one of yours and the biggest rises held by nobody and by rivals, breakouts first", () =>
    Effect.gen(function* () {
      const asked: Array<ReadonlyArray<string>> = []
      const found = yield* board<never, never>(
        [
          row("mine", "mine", [flat]),
          row("wire", "free"),
          row("break", "free", [up, xgi]),
          row("rival", "rival", [up], split("boosted")),
          row("rival2", "rival"),
          row("still", "free", [flat]),
        ],
        {
          recent: "r",
          season: "s",
          limit: 1,
          reasons: (rows) =>
            Effect.sync(() => {
              asked.push(rows.map((t) => t.player_id))
              return new Map([["break", split("boosted")]])
            }),
        },
      )

      assert.deepStrictEqual(found.trends.map((t) => t.player_id), ["break", "rival", "mine"])
      assert.deepStrictEqual(asked, [["break"]])
      assert.deepStrictEqual(found.trends.map((t) => t.reason?.direction ?? null), ["boosted", "boosted", null])
      assert.deepStrictEqual([found.wire_rising, found.wire_breakouts, found.watchable], [2, 1, false])
      const plain = yield* board<never, never>([row("wire", "free")], { recent: "r", season: "s", watchable: true })
      assert.deepStrictEqual([plain.trends[0]?.reason, plain.watchable], [null, true])
    }))

  it("names the teammate a role grew in his absence, where a reading says so", () => {
    assert.strictEqual(boosted([split("leans"), split("boosted")])?.direction, "boosted")
    assert.isNull(boosted([split("leans")]))
  })
})
