import { assert, describe, it } from "@effect/vitest"
import { DateTime } from "effect"
import * as Dates from "./Dates"

describe("dates as a person reads them", () => {
  it("refuses a day that does not exist, as Python's date does", () => {
    assert.isNull(Dates.day(2026, 4, 31))
    assert.isNull(Dates.day(2026, 13, 1))
    assert.isNull(Dates.day(2026, 0, 1))
    assert.isNull(Dates.day(2026, 1, 0))
    assert.isNull(Dates.day(2027, 2, 29))
    assert.deepStrictEqual(Dates.day(2028, 2, 29), { year: 2028, month: 2, day: 29 })
  })

  it("reads and writes ISO days, the first ten characters only", () => {
    assert.deepStrictEqual(Dates.parseDay("2026-11-28T10:00:00Z"), { year: 2026, month: 11, day: 28 })
    assert.isNull(Dates.parseDay("28 Nov"))
    assert.isNull(Dates.parseDay("2026-02-30"))
    assert.strictEqual(Dates.iso({ year: 26, month: 3, day: 4 }), "0026-03-04")
  })

  it("counts days between, and says which is on or after", () => {
    const a = { year: 2026, month: 11, day: 30 }
    const b = { year: 2026, month: 12, day: 6 }
    assert.strictEqual(Dates.daysBetween(a, b), 6)
    assert.isTrue(Dates.onOrAfter(b, a))
    assert.isTrue(Dates.onOrAfter(a, a))
    assert.isFalse(Dates.onOrAfter(a, b))
  })

  it("formats days and spans as the app writes them", () => {
    const sat = { year: 2026, month: 8, day: 29 }
    assert.strictEqual(Dates.weekday(sat), 5)
    assert.strictEqual(Dates.dayMonth(sat), "29 Aug")
    assert.strictEqual(Dates.weekdayDayMonth(sat), "Sat 29 Aug")
    assert.strictEqual(Dates.span(sat, sat), "29 Aug")
    assert.strictEqual(Dates.span({ year: 2026, month: 11, day: 19 }, { year: 2026, month: 11, day: 23 }), "19-23 Nov")
    assert.strictEqual(Dates.span({ year: 2026, month: 11, day: 30 }, { year: 2026, month: 12, day: 6 }), "30 Nov - 6 Dec")
  })

  it("reads an instant on the UTC clock", () => {
    const instant = DateTime.makeUnsafe("2026-08-29T14:05:00Z")
    assert.deepStrictEqual(Dates.utcDay(instant), { year: 2026, month: 8, day: 29 })
    assert.strictEqual(Dates.atTime(instant), "Sat 29 Aug, 14:05")
  })
})
