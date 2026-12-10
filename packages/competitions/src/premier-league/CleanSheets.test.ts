import { assert, describe, it } from "@effect/vitest"
import { Fpl } from "@fo/platforms"
import { catalog, fixture, player } from "../support/Fpl"
import { cleanSheet, conceded, NO_STRENGTH, PRIOR_MATCHES, strength } from "./CleanSheets"

const against = (club: string, difficulty: number, home = true): Fpl.Opponent => ({
  club,
  difficulty,
  home,
  started: false,
  finished: false,
  kickoff: null,
})

describe("a club's clean-sheet odds", () => {
  it("reads nothing into a season not started, and stands on the fixture's difficulty then", () => {
    const none = strength(catalog(player({ id: 1 })), [fixture(1, "ARS", "LIV")])

    assert.strictEqual(none, NO_STRENGTH)
    assert.isNull(conceded(none, "ARS", against("LIV", 2)))
    assert.strictEqual(cleanSheet(none, "ARS", against("LIV", 2)), 0.4)
    assert.strictEqual(cleanSheet(none, "ARS", against("LIV", 0)), 0.3)
    assert.strictEqual(cleanSheet(none, "ARS", against("LIV", 9)), 0.3)
  })

  it("rates attack and defence from the catalog's expected goals, settled toward the league's average", () => {
    const players = catalog(
      player({ id: 1, team: "ARS", expectedGoals: 3 }),
      player({ id: 2, team: "LIV", expectedGoals: 1 }),
      player({ id: 3, team: "ARS", position: "GKP", expectedGoalsConceded: 1 }),
      player({ id: 4, team: "LIV", position: "GKP", expectedGoalsConceded: 3 }),
    )
    const found = strength(players, [fixture(1, "ARS", "LIV", { started: true, homeScore: 2, awayScore: 0 })])

    assert.strictEqual(found.average, 2)
    assert.strictEqual(found.attack.get("ARS"), (3 / 2 + PRIOR_MATCHES) / (1 + PRIOR_MATCHES))
    assert.strictEqual(found.defence.get("LIV"), (3 / 2 + PRIOR_MATCHES) / (1 + PRIOR_MATCHES))
    assert.isAbove(found.home, 1)
    const home = conceded(found, "LIV", against("ARS", 4, true))
    const away = conceded(found, "LIV", against("ARS", 4, false))
    assert.isAbove(away!, home!)
    assert.strictEqual(cleanSheet(found, "LIV", against("ARS", 4)), Math.exp(-home!))
    assert.isNull(conceded(found, "CHE", against("ARS", 4)))
  })

  it("falls back to the real goals where the catalog carries no expected ones, and reads a goalless season as nothing", () => {
    const players = catalog(player({ id: 1, team: "ARS" }))
    const scored = strength(players, [fixture(1, "ARS", "LIV", { finished: true, homeScore: 1, awayScore: 3 })])
    const goalless = strength(players, [fixture(1, "ARS", "LIV", { finished: true })])

    assert.strictEqual(scored.average, 2)
    assert.isBelow(scored.home, 1)
    assert.strictEqual(goalless, NO_STRENGTH)
  })
})
