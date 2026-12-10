import { assert, describe, it } from "@effect/vitest"
import { type LoggedMove, Make, NotFoundError, Shapes, type Stat } from "@fo/domain"
import { Effect } from "effect"
import * as Builds from "./Builds"
import * as Logs from "./Logs"

describe("a league's category profile", () => {
  it("counts each category's weeks won, lost and split, in the league's order; none in a points league", () => {
    const row = (week: number, categories: Readonly<Record<string, "won" | "lost" | "drawn">>) =>
      ({ ...Shapes.scheduleRow({ label: `Week ${week}`, week, date: "" }), categories })
    const profile = Builds.categoryProfile([row(1, { PTS: "won", REB: "lost" }), row(2, {}), row(3, { PTS: "drawn", REB: "lost" })])

    assert.deepStrictEqual(profile.weeks.map((w) => w.week), [1, 3])
    assert.deepStrictEqual(profile.totals, [
      { name: "PTS", won: 1, lost: 0, tied: 1 },
      { name: "REB", won: 0, lost: 2, tied: 0 },
    ])
    assert.isTrue(Builds.scoresCategories(profile))
    assert.isFalse(Builds.scoresCategories(Builds.categoryProfile([row(1, {})])))
  })

})

describe("how each move made has gone", () => {
  const move = (key: string, week: number | null): LoggedMove => ({
    key,
    kind: "transfer",
    title: key,
    reason: "",
    verdict: null,
    win_change: null,
    pickup: null,
    swings: [],
    into: [{ player_id: "1", name: "" }],
    out: [{ player_id: "2", name: "Two" }],
    suggested_at: "2026-12-01T00:00:00Z",
    made_at: "2026-12-02T00:00:00Z",
    week,
    outcome: [],
  })
  const since = (value: string): Stat => Make.stat({ label: "Since", value })

  it.effect("reads each round once, and leaves a round that will not read as it was", () =>
    Effect.gen(function* () {
      const asked: Array<readonly [ReadonlyArray<string>, number]> = []
      const port = {
        scoredSince: (_league: string, ids: ReadonlyArray<string>, week: number) =>
          Effect.sync(() => void asked.push([ids, week])).pipe(
            Effect.flatMap(() =>
              week === 4 ? Effect.fail(new NotFoundError({ detail: "down" })) : Effect.succeed({ "1": since("9.0 pts in 2 gameweeks") }),
            ),
          ),
      }
      const found = yield* Logs.withOutcomes([move("a", 3), move("b", 3), move("c", 4), move("d", null)], port, "1")

      assert.deepStrictEqual(asked, [[["1", "2"], 3], [["1", "2"], 4]])
      assert.deepStrictEqual(found.map((m) => m.outcome.map((s) => `${s.label}: ${s.value}`)), [
        ["In · 1: 9.0 pts in 2 gameweeks"],
        ["In · 1: 9.0 pts in 2 gameweeks"],
        [],
        [],
      ])
    }))
})
