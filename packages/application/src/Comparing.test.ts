import { assert, describe, it } from "@effect/vitest"
import { Details, Make, type PlayerDetail } from "@fo/domain"
import { Effect } from "effect"
import * as Comparing from "./Comparing"

const drawer = (name: string, fields: Partial<PlayerDetail> = {}) =>
  Details.playerDetail({ player_id: name, name, position: "MID", tabs: ["Week", "Log"], ...fields })

describe("players side by side", () => {
  it.effect("lays each heading of the first tab on one grid, a figure only some have absent for the rest, the best marked", () =>
    Effect.gen(function* () {
      const a = drawer("A", {
        groups: [
          Make.statGroup({ title: "This week", stats: [Make.stat({ label: "Form", value: "6.5", better: "higher" }), Make.stat({ label: "Read", value: "x", url: "u" })] }),
          Make.statGroup({ title: "Later", tab: "Log", stats: [Make.stat({ label: "Hidden", value: "1" })] }),
        ],
        tables: [
          Details.statTable({ title: "By season", columns: ["2026/27", "2025/26"], rows: [Details.statRow({ label: "Points", values: ["1,234", "90"], better: "higher" }), Details.statRow({ label: "Empty", values: [] })] }),
          Details.statTable({ title: "Game log", columns: ["Pts"], rows: [Details.statRow({ label: "GW1", values: ["2"] })] }),
        ],
      })
      const b = drawer("B", {
        tabs: [],
        groups: [
          Make.statGroup({ title: "This week", stats: [Make.stat({ label: "Form", value: "7.0" }), Make.stat({ label: "Snap share, last 3", value: "80%" })] }),
        ],
      })
      const compared = yield* Comparing.comparison([a, b])

      assert.deepStrictEqual(compared.tables.map((t) => [t.title, t.columns, t.absent]), [
        ["This week", ["A", "B"], "—"],
        ["2026/27 season", ["A", "B"], "—"],
      ])
      assert.deepStrictEqual(compared.tables[0]?.rows.map((r) => [r.label, r.values, r.better, r.best]), [
        ["Form", ["6.5", "7.0"], "higher", [1]],
        ["Snap share, recent", ["—", "80% (last 3)"], null, []],
      ])
      assert.deepStrictEqual(compared.tables[1]?.rows.map((r) => [r.values, r.best]), [[["1,234", "—"], []]])
      assert.deepStrictEqual(compared.players.map((p) => [p.groups.length, p.tables.length, p.tabs.length]), [[0, 0, 0], [0, 0, 0]])
    }))

  it("marks the lowest where lower is better, nothing where all tie or fewer than two compare", () => {
    assert.deepStrictEqual(Comparing.best(["£5.0m", "£4.5m", "n/a"], "lower"), [1])
    assert.deepStrictEqual(Comparing.best(["#2", "#2"], "lower"), [])
    assert.deepStrictEqual(Comparing.best(["3", "prose"], "higher"), [])
    assert.deepStrictEqual(Comparing.best(["3", "4"], null), [])
    assert.deepStrictEqual(Comparing.recent("Snaps, last game", "9"), ["Snaps, recent", "9 (last game)"])
  })

  it.effect("refuses none, or more than four", () =>
    Effect.gen(function* () {
      const none = yield* Effect.flip(Comparing.comparison([]))
      const five = yield* Effect.flip(Comparing.comparison(["a", "b", "c", "d", "e"].map((n) => drawer(n))))

      assert.strictEqual(none.detail, "Compare 1 to 4 players.")
      assert.strictEqual(five.code, "invalid_request")
    }))
})
