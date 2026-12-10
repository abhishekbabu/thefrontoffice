import { assert, describe, it } from "@effect/vitest"
import { type ActivityMove, type ActivityRow, Shapes } from "@fo/domain"
import * as Managers from "./Managers"

const move = (manager: string, change: "added" | "dropped", position = "MID", player_id = "1"): ActivityMove => ({
  player_id,
  player: "p",
  position,
  team: "ARS",
  change,
  manager,
  team_id: `id-${manager}`,
})

const row = (moves: ReadonlyArray<ActivityMove>, fields: Partial<ActivityRow> = {}): ActivityRow =>
  Shapes.activityRow({ when: "w", who: "x", what: "y", moves: [...moves], ...fields })

describe("each manager's style", () => {
  it("counts a trade for each team it gave players to, its partners most first, and an add off the wire", () => {
    const trade = (a: string, b: string) => row([move(a, "added"), move(b, "added"), move(a, "dropped")])
    const profiles = Managers.profile({
      weeks: 2,
      teams: [Shapes.teamRef({ team_id: "7", name: "Ann", is_mine: true }), Shapes.teamRef({ team_id: "", name: "Quiet" })],
      moves: [
        trade("Ann", "Bob"),
        trade("Ann", "Cy"),
        trade("Ann", "Bob"),
        row([move("Bob", "added")], { at: "2026-09-01T10:00:00Z" }),
        row([move("Bob", "added"), move("Bob", "added", "MID", "")], { at: "2026-09-03T10:00:00Z" }),
        row([move("Cy", "dropped")]),
      ],
    })
    const by = new Map(profiles.profiles.map((p) => [p.team, p]))

    assert.deepStrictEqual(profiles.profiles.map((p) => p.team), ["Ann", "Bob", "Cy", "Quiet"])
    assert.deepStrictEqual(
      [by.get("Ann")?.style, by.get("Ann")?.partners, by.get("Ann")?.team_id, by.get("Ann")?.is_mine],
      ["dealer", [{ team: "Bob", trades: 2 }, { team: "Cy", trades: 1 }], "7", true],
    )
    assert.deepStrictEqual([by.get("Bob")?.adds, by.get("Bob")?.adds_per_week, by.get("Bob")?.days_between_adds], [2, 1, 2])
    assert.deepStrictEqual([by.get("Quiet")?.style, by.get("Quiet")?.team_id, by.get("Quiet")?.days_between_adds], ["holder", "", null])
    assert.deepStrictEqual([profiles.dealer_trades, profiles.streamer_adds, profiles.beat_share, profiles.bids], [2, 0, 0.7, []])
  })

  it("reads an empty season as nobody styled, the dealer bar at its floor", () => {
    const profiles = Managers.profile({ weeks: 1, teams: [], moves: [] })

    assert.deepStrictEqual([profiles.profiles, profiles.dealer_trades, profiles.streamer_adds], [[], 2, 0])
  })
})

describe("the blind-bid guide", () => {
  it("suggests a bid by position where it has enough bids, from every position's where it has too few", () => {
    const bid = (position: string, value: number) => row([move("Ann", "added", position)], { bid_value: value })
    const guide = Managers.bidGuide([
      ...[1, 2, 3, 4, 10].map((v) => bid("RB", v)),
      bid("QB/WR", 8),
      row([move("Ann", "added", "")], { bid_value: 5 }),
      row([move("Ann", "added"), move("Bob", "added")], { bid_value: 3 }),
      row([move("Ann", "added")]),
    ])

    assert.deepStrictEqual(guide.map((g) => [g.position, g.bids, g.median, g.top, g.suggested, g.beats, g.pooled]), [
      ["RB", 5, 3, 10, 5, 0.8, false],
      ["QB", 1, 8, 8, 9, 0.83, true],
    ])
    assert.strictEqual(Managers.primary(" PG,SG"), "PG")
    assert.deepStrictEqual(Managers.suggest([1, 2]), [3, 1])
  })

  it("reads the median of an even count as the mean of its middle two", () => {
    const bid = (value: number) => row([move("Ann", "added", "RB")], { bid_value: value })
    assert.strictEqual(Managers.bidGuide([bid(1), bid(4)])[0]?.median, 2.5)
  })
})
