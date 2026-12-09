import { assert, describe, it } from "@effect/vitest"
import { Shapes } from "@fo/domain"
import * as Grid from "./ScheduleGrid"

const periods = [Shapes.gridPeriod({ key: "1", label: "W1" }), Shapes.gridPeriod({ key: "2", label: "W2" })]

describe("the schedule grid's rows", () => {
  it("counts each club's players on either side, whatever the platform's casing", () => {
    assert.deepStrictEqual([...Grid.held(["ars", "ARS", "liv"], ["LIV"])].sort(), [
      ["ARS", [2, 0]],
      ["LIV", [1, 1]],
    ])
    assert.deepStrictEqual([...Grid.held(["ars"])], [["ARS", [1, 0]]])
  })

  it("lays out a row per club alphabetically, skipping a game outside the periods, each opponent read for its strength", () => {
    const found = Grid.rows(
      periods,
      [
        [0, "liv", "ars"],
        [5, "ARS", "CHE"],
        [-1, "ARS", "CHE"],
      ],
      (club) => [Shapes.gridStrength({ rank: club === "ARS" ? 2 : 4, scale: 5 })],
      undefined,
      ["mci"],
    )

    assert.deepStrictEqual(found.map((row) => [row.club, row.yours]), [["ARS", 0], ["LIV", 0], ["MCI", 0]])
    assert.deepStrictEqual(found[0]?.games[0]?.map((g) => [g.opponent, g.home, g.strength[0]?.rank]), [["LIV", false, 4]])
    assert.deepStrictEqual([Grid.difficulty(found[0]!), Grid.blanks(found[0]!), Grid.doubles(found[0]!)], [4, 1, 0])
  })

  it("sums only a game's rank against every position, an unranked game as nothing", () => {
    const row = Shapes.gridRow({
      club: "ARS",
      games: [
        [
          Shapes.gridGame({ opponent: "LIV", home: true, strength: [Shapes.gridStrength({ position: "QB", rank: 9, scale: 32 })] }),
          Shapes.gridGame({ opponent: "CHE", home: true, strength: [Shapes.gridStrength({ rank: 3, scale: 5 })] }),
        ],
      ],
    })

    assert.deepStrictEqual([Grid.difficulty(row), Grid.doubles(row)], [3, 1])
    assert.deepStrictEqual(Grid.withFigures([row], [["n", Grid.doubles]])[0]?.figures, { n: 1 })
  })
})
