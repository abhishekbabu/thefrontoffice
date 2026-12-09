import { assert, describe, it } from "@effect/vitest"
import { ordinal } from "./Places"

describe("ordinal", () => {
  it("says a place as a person does, the teens all 'th'", () => {
    assert.deepStrictEqual(
      [1, 2, 3, 4, 11, 12, 13, 21, 22, 23, 101, 111].map(ordinal),
      ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd", "23rd", "101st", "111th"],
    )
  })
})
