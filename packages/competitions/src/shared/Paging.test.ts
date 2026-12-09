import { Make, Order } from "@fo/domain"
import { assert, describe, it } from "@effect/vitest"
import { Effect } from "effect"
import * as Paging from "./Paging"

const card = (id: string, position: string, club: string, extra: Record<string, string> = {}, pickup: "streamer" | "keeper" | null = null) =>
  Make.playerCard({ player_id: id, club, pickup, columns: { [Make.POSITION_COLUMN]: position, Player: `P${id}`, ...extra }, values: { Price: Number(id) } })

const ranked = [
  card("1", "MID", "ARS", { Status: "doubtful" }, "keeper"),
  card("2", "DEF", "LIV"),
  card("3", "PG,SG", "ars", {}, "streamer"),
  card("4", "", "CHE"),
]

describe("a page of a ranked player list", () => {
  it("offers every position in the pool, keeps the ranking, and windows it", () => {
    const page = Paging.page(ranked, Order.playerQuery({ offset: 1, limit: 2 }))

    assert.deepStrictEqual(page.positions, ["DEF", "MID", "PG,SG"])
    assert.deepStrictEqual(page.players.map((p) => p.player_id), ["2", "3"])
    assert.deepStrictEqual([page.total, page.offset, page.limit], [4, 1, 2])
  })

  it("keeps the rows asked for: by id, pickup, position, club and search across columns", () => {
    const ids = (query: Partial<Order.PlayerQuery>, filters?: ReadonlyMap<string, ReadonlySet<string>>) =>
      Paging.page(ranked, Order.playerQuery(query), filters).players.map((p) => p.player_id)

    assert.deepStrictEqual(ids({ ids: ["2", "4"] }), ["2", "4"])
    assert.deepStrictEqual(ids({ pickup: "keeper" }), ["1"])
    assert.deepStrictEqual(ids({ position: "MID" }), ["1"])
    assert.deepStrictEqual(ids({ club: "ARS" }), ["1", "3"])
    assert.deepStrictEqual(ids({ search: "DOUBT" }), ["1"])
    assert.deepStrictEqual(ids({ position: "G" }, new Map([["G", new Set(["PG", "SG"])]])), ["3"])
  })

  it("offers the sport's own positions where it names them, and orders by a column", () => {
    const page = Paging.page(ranked, Order.playerQuery({ sort: "Price", descending: false }), new Map([["G", new Set(["PG"])]]))

    assert.deepStrictEqual(page.positions, ["G"])
    assert.deepStrictEqual(page.players.map((p) => p.player_id), ["1", "2", "3", "4"])
  })

  it.effect("names a list it offers as offered, the whole pool without one, and refuses any other", () =>
    Effect.gen(function* () {
      assert.strictEqual(yield* Paging.view(Order.playerQuery(), ["Trending"]), "")
      assert.strictEqual(yield* Paging.view(Order.playerQuery({ view: "trending" }), ["Trending"]), "Trending")
      const none = yield* Effect.flip(Paging.view(Order.playerQuery({ view: "IR" }), []))
      const other = yield* Effect.flip(Paging.view(Order.playerQuery({ view: "it's" }), ["Trending", "IR"]))
      const quoted = yield* Effect.flip(Paging.view(Order.playerQuery({ view: 'a"b\'' }), []))

      assert.strictEqual(none.code, "invalid_request")
      assert.strictEqual(none.detail, "No player list called 'IR': none here.")
      assert.strictEqual(other.detail, `No player list called "it's": one of Trending, IR.`)
      assert.strictEqual(quoted.detail, "No player list called 'a\"b\\'': none here.")
    }))
})
