import { assert, describe, it } from "@effect/vitest"
import { Effect } from "effect"
import * as PyJson from "./PyJson"

describe("PyJson.dumps, Python's json.dumps", () => {
  it.effect("spells floats as repr does", () =>
    Effect.sync(() => {
      const cases: ReadonlyArray<readonly [number, string]> = [
        [0.1, "0.1"],
        [1e-5, "1e-05"],
        [0.0001, "0.0001"],
        [1.5e16, "1.5e+16"],
        [1e22, "1e+22"],
        [9.1e15, "9100000000000000.0"],
        [-2.5e-7, "-2.5e-07"],
        [2.5e-300, "2.5e-300"],
        [7, "7"],
        [-0, "-0.0"],
        [Number.NaN, "NaN"],
        [Number.POSITIVE_INFINITY, "Infinity"],
        [Number.NEGATIVE_INFINITY, "-Infinity"],
      ]
      for (const [value, spelled] of cases) assert.strictEqual(PyJson.dumps(value), spelled, String(value))
    }))

  it.effect("escapes everything outside printable ASCII, a UTF-16 unit at a time", () =>
    Effect.sync(() => {
      assert.strictEqual(PyJson.dumps("é ⚽ 🏆"), '"\\u00e9 \\u26bd \\ud83c\\udfc6"')
      assert.strictEqual(PyJson.dumps('"\\\n\r\t\b\f\u0001\u007f'), '"\\"\\\\\\n\\r\\t\\b\\f\\u0001\\u007f"')
    }))

  it.effect("separates items as Python does and leaves out what JSON cannot hold", () =>
    Effect.sync(() => {
      assert.strictEqual(PyJson.dumps({ a: [1, true, null], b: undefined, c: {} }), '{"a": [1, true, null], "c": {}}')
      assert.strictEqual(PyJson.dumps(undefined), "null")
      assert.throws(() => PyJson.dumps(() => 1), TypeError)
    }))
})

describe("PyJson.loads, Python's json.loads", () => {
  it.effect("reads the bare NaN and infinities Python writes, but not inside a string", () =>
    Effect.sync(() => {
      assert.deepStrictEqual(PyJson.loads('[NaN, -Infinity, "NaN", {"Infinity": Infinity}]'), [
        Number.NaN,
        Number.NEGATIVE_INFINITY,
        "NaN",
        { Infinity: Number.POSITIVE_INFINITY },
      ])
      assert.throws(() => PyJson.loads("{"), SyntaxError)
    }))
})
