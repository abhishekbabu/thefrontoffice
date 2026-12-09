import { assert, describe, it } from "@effect/vitest"
import { Option } from "effect"
import { firstDifference } from "./Golden"

const at = (left: unknown, right: unknown) => Option.map(firstDifference(left, right), (d) => d.path)

describe("two answers compared as data", () => {
  it("reads numbers within the tolerance as the same, and further apart as not", () => {
    assert.isTrue(Option.isNone(firstDifference(0.1 + 0.2, 0.3)))
    assert.isTrue(Option.isNone(firstDifference(0, 0)))
    assert.deepStrictEqual(firstDifference(1, 1.001), Option.some({ path: "$", left: 1, right: 1.001 }))
    assert.isTrue(Option.isNone(firstDifference(1, 1.001, "$", 0.01)))
  })

  it("ignores the order of an object's keys, and names a key only one side has", () => {
    assert.isTrue(Option.isNone(firstDifference({ a: 1, b: [1, "x"] }, { b: [1, "x"], a: 1 })))
    assert.deepStrictEqual(at({ a: 1 }, { a: 1, b: 2 }), Option.some("$.b"))
    assert.deepStrictEqual(at({ a: 1, c: 2 }, { a: 1 }), Option.some("$.c"))
  })

  it("names the path where nested answers part, quoting keys that are no identifier", () => {
    assert.deepStrictEqual(at({ players: [{ columns: { "G left": "1" } }] }, { players: [{ columns: { "G left": "2" } }] }), Option.some('$.players[0].columns["G left"]'))
    assert.deepStrictEqual(at([1, 2], [1, 2, 3]), Option.some("$.length"))
    assert.deepStrictEqual(at([1, 2], [1, 3]), Option.some("$[1]"))
  })

  it("holds strings, nulls and flags to be exact, and a value to its kind", () => {
    assert.deepStrictEqual(at("a", "b"), Option.some("$"))
    assert.isTrue(Option.isNone(firstDifference(null, null)))
    assert.deepStrictEqual(at(true, false), Option.some("$"))
    assert.deepStrictEqual(at([], {}), Option.some("$"))
    assert.deepStrictEqual(at(1, "1"), Option.some("$"))
  })
})
