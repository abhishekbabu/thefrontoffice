import { assert, describe, it } from "@effect/vitest"
import { readFileSync } from "node:fs"
import * as Py from "./Py"

/**
 * What CPython answered for each figure, dumped by running the same calls in
 * Python (`round`, f-strings, `sum`), so these hold the port to the oracle.
 */
interface Fixture {
  readonly rows: ReadonlyArray<{
    readonly x: number
    readonly r0: number
    readonly r1: number
    readonly r2: number
    readonly f0: string
    readonly f1: string
    readonly f2: string
    readonly p: string
  }>
  readonly sums: ReadonlyArray<{ readonly v: ReadonlyArray<number>; readonly s: number }>
}

const fixture = JSON.parse(readFileSync(new URL("Py.fixture.json", import.meta.url), "utf8")) as Fixture

describe("Python's arithmetic", () => {
  it("rounds and formats every figure as CPython did, ties to even", () => {
    for (const row of fixture.rows) {
      assert.strictEqual(Py.round(row.x), row.r0, `round(${row.x})`)
      assert.strictEqual(Py.round(row.x, 1), row.r1, `round(${row.x}, 1)`)
      assert.strictEqual(Py.round(row.x, 2), row.r2, `round(${row.x}, 2)`)
      assert.strictEqual(Py.fixed(row.x, 0), row.f0, `${row.x}:.0f`)
      assert.strictEqual(Py.fixed(row.x, 1), row.f1, `${row.x}:.1f`)
      assert.strictEqual(Py.fixed(row.x, 2), row.f2, `${row.x}:.2f`)
      assert.strictEqual(Py.percent(row.x / 100), row.p, `${row.x / 100}:.0%`)
    }
  })

  it("sums floats with CPython's compensation, to the last bit", () => {
    for (const { v, s } of fixture.sums) assert.strictEqual(Py.sum(v), s)
    assert.strictEqual(Py.sum([]), 0)
    assert.isNaN(Py.mean([]))
    assert.strictEqual(Py.mean([1, 2, 6]), 3)
  })

  it("keeps an infinite sum infinite rather than turning it into NaN", () => {
    assert.strictEqual(Py.sum([Infinity, 1]), Infinity)
  })

  it("leaves what has no digits to round as it is", () => {
    assert.strictEqual(Py.round(Infinity, 1), Infinity)
    assert.strictEqual(Py.round(1e22, 1), 1e22)
    assert.strictEqual(Py.fixed(Number.NaN, 1), "nan")
    assert.strictEqual(Py.fixed(-Infinity, 1), "-inf")
    assert.strictEqual(Py.fixed(Infinity, 1), "inf")
  })

  it("groups thousands and writes a whole number out in full", () => {
    assert.strictEqual(Py.grouped(1234567), "1,234,567")
    assert.strictEqual(Py.grouped(-1000), "-1,000")
    assert.strictEqual(Py.grouped(12), "12")
    assert.strictEqual(Py.int(1e21), "1000000000000000000000")
  })

  it("orders text by code point and keys as tuples, False first", () => {
    assert.isBelow(Py.compareText("ｚ", "😀"), 0)
    assert.isAbove(Py.compareText("ab", "a"), 0)
    assert.deepStrictEqual(Py.sorted(["b", "a", "c"], (s) => s), ["a", "b", "c"])
    assert.deepStrictEqual(
      Py.sorted([{ n: 1, s: "b" }, { n: 1, s: "a" }, { n: 0, s: "z" }], (x) => [x.n, x.s]).map((x) => x.s),
      ["z", "a", "b"],
    )
    assert.deepStrictEqual(Py.sorted([true, false], (x) => x), [false, true])
    assert.deepStrictEqual(Py.sorted([[1, "x"] as const, [1] as const], (x) => [...x]), [[1], [1, "x"]])
  })

  it("keeps ties in their order when reversed, as Python's reverse sort does", () => {
    const items = [
      { id: "a", v: 1 },
      { id: "b", v: 2 },
      { id: "c", v: 1 },
    ]
    assert.deepStrictEqual(Py.sorted(items, (x) => x.v, true).map((x) => x.id), ["b", "a", "c"])
  })

  it("takes the first of the largest and of the smallest", () => {
    const items = [
      { id: "a", v: 1 },
      { id: "b", v: 3 },
      { id: "c", v: 3 },
      { id: "d", v: 1 },
    ]
    assert.strictEqual(Py.maxBy(items, (x) => x.v)?.id, "b")
    assert.strictEqual(Py.minBy(items, (x) => [x.v])?.id, "a")
    assert.isUndefined(Py.maxBy([], (x: number) => x))
    assert.isUndefined(Py.minBy([], (x: number) => x))
  })

  it("folds case as casefold does", () => {
    assert.strictEqual(Py.casefold("Straße"), "strasse")
  })
})
