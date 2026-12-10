import { assert, describe, it } from "@effect/vitest"
import { context, type Move } from "@fo/domain"
import { DateTime, Effect } from "effect"
import { digest } from "./Answers"
import * as Scouting from "./Scouting"

const answer = (action: Move["action"], player: string, replaces = "") =>
  Scouting.move({ action, player, position: "MID", team: "ARS", metric: "1 pt", rationale: "", replaces, replaces_rationale: "" })

describe("a move the model suggests", () => {
  it("is worded as an instruction, naming who it replaces only where the action takes someone out", () => {
    assert.strictEqual(answer("TRANSFER", "Saka", "Palmer").title, "Bring in Saka for Palmer")
    assert.strictEqual(answer("CAPTAIN", "Saka", "Palmer").title, "Captain Saka")
  })

  it.effect("is not shown where it lets an untouchable go, repeats a listed item, or adds someone worth less than his drop", () =>
    Effect.gen(function* () {
      const moves = [
        answer("TRANSFER", "Saka (MID, ARS)", "Palmer"),
        answer("DROP", "palmer"),
        answer("START", "Rice"),
        answer("ADD", "Cheap", "Dear"),
        answer("ADD", "Dear", "Cheap"),
      ]
      const found = yield* Scouting.standingMoves(
        moves,
        context("", { untouchable: new Set(["Palmer"]), listed: new Set(["Rice"]), worth: { Cheap: 1, Dear: 5 } }),
      )

      assert.deepStrictEqual(
        found.map((m) => m.title),
        ["Add Dear, drop Cheap"],
      )
    }),
  )
})

describe("whether a kept judgment is due again", () => {
  const task = (key: string) => ({ key, fingerprint: key }) as never
  const judged = (keys: ReadonlyArray<string>, prompt: string, at: string) => ({
    answer: { situation: "", focus: [], moves: [], strategy: "", tasks: keys.map(task), headline: [] },
    inputs: digest(prompt),
    answered_at: at,
  })
  const now = DateTime.makeUnsafe("2026-12-10T20:00:00Z")

  it("is due at once for an item it never saw, and never for the week it judged as it is", () => {
    const week = context("prompt", { tasks: [task("a"), task("b")] })

    assert.isTrue(Scouting.due(judged(["a"], "prompt", "2026-12-10T19:00:00Z"), week, now))
    assert.isFalse(Scouting.due(judged(["a", "b"], "prompt", "2026-12-01T00:00:00Z"), week, now))
  })

  it("is due for a reworded list only once twelve hours old", () => {
    const week = context("reworded", { tasks: [task("a")] })

    assert.isFalse(Scouting.due(judged(["a"], "prompt", "2026-12-10T09:00:00Z"), week, now))
    assert.isTrue(Scouting.due(judged(["a"], "prompt", "2026-12-10T07:00:00Z"), week, now))
  })
})
