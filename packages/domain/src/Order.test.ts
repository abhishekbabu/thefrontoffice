import { assert, describe, it } from "@effect/vitest"
import * as Make from "./Make"
import * as Order from "./Order"

const card = (id: string, columns: Record<string, string>, values: Record<string, number> = {}) =>
  Make.playerCard({ player_id: id, club: "ARS", columns, values })

const ids = (cards: ReadonlyArray<{ readonly player_id: string }>) => cards.map((c) => c.player_id)

describe("ordering a player list", () => {
  it("leaves the competition's own ranking where no column is named", () => {
    const cards = [card("1", {}), card("2", {})]
    assert.strictEqual(Order.ordered(Order.playerOrder(), cards), cards)
  })

  it("orders by the number behind a column, blanks last both ways", () => {
    const cards = [card("1", {}, { Price: 5 }), card("2", {}), card("3", {}, { Price: 9 })]
    assert.deepStrictEqual(ids(Order.ordered(Order.playerOrder({ sort: "Price" }), cards)), ["3", "1", "2"])
    assert.deepStrictEqual(ids(Order.ordered(Order.playerOrder({ sort: "Price", descending: false }), cards)), ["1", "3", "2"])
  })

  it("orders a column with no number by its text, case folded, blanks last", () => {
    const cards = [card("1", { Player: "bob" }), card("2", { Player: "" }), card("3", { Player: "Alice" }), card("4", {})]
    assert.deepStrictEqual(ids(Order.ordered(Order.playerOrder({ sort: "Player", descending: false }), cards)), ["3", "1", "2", "4"])
  })

  it("fills a query's defaults, and keeps what is asked", () => {
    assert.deepStrictEqual(Order.playerQuery(), {
      sort: "",
      descending: true,
      offset: 0,
      limit: Order.PAGE_SIZE,
      position: "",
      club: "",
      search: "",
      view: "",
      pickup: null,
      ids: [],
    })
    const asked = Order.playerQuery({ sort: "Price", descending: false, offset: 5, limit: 10, position: "MID", club: "ARS", search: "x", view: "v", pickup: "keeper", ids: ["1"] })
    assert.deepStrictEqual([asked.offset, asked.limit, asked.position, asked.club, asked.search, asked.view, asked.pickup, asked.ids], [5, 10, "MID", "ARS", "x", "v", "keeper", ["1"]])
    assert.strictEqual(Order.MAX_PAGE, 200)
  })
})
