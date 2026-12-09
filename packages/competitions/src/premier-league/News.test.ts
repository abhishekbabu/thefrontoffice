import { assert, describe, it } from "@effect/vitest"
import { instant, player } from "../support/Fpl"
import { expectedReturn, read } from "./News"

const flagged = (news: string, added: string | null = "2026-11-20T09:00:00Z") =>
  player({ id: 1, status: "i", chanceOfPlaying: 0, news, newsAdded: added === null ? null : instant(added) })

describe("FPL's news on a player", () => {
  it("parts what is wrong from the club's word, and dates the return in the year the news was set or the next", () => {
    assert.deepStrictEqual(read(flagged("Knee injury - Expected back 28 Nov")), {
      what: "Knee injury",
      word: "Expected back 28 Nov",
      returns: { year: 2026, month: 11, day: 28 },
    })
    assert.deepStrictEqual(read(flagged("Suspended until 03 jan")).returns, { year: 2027, month: 1, day: 3 })
    assert.deepStrictEqual(read(flagged("Has joined another club")), { what: "", word: "Has joined another club", returns: null })
  })

  it("names no day for a line without one, a month it does not know, a day no month has, or news never dated", () => {
    assert.isNull(read(flagged("Thigh injury - Unknown return date")).returns)
    assert.isNull(read(flagged("Expected back 28 Foo")).returns)
    assert.isNull(read(flagged("Expected back 31 Feb")).returns)
    assert.isNull(read(flagged("Expected back 28 Nov", null)).returns)
    // Next year's 29 Feb does not exist either.
    assert.isNull(read(flagged("Expected back 29 Feb", "2027-03-01T09:00:00Z")).returns)
  })

  it("says when he is due back for a player it flags, firm only on a named day, and nothing for one fit", () => {
    const firm = expectedReturn(flagged("Knee injury - Expected back 28 Nov"))
    const open = expectedReturn(flagged("Knee injury - Unknown return date", null))

    assert.deepStrictEqual(firm, {
      day: "2026-11-28",
      firm: true,
      source: "FPL",
      status: "injured 0%",
      word: "Knee injury - Expected back 28 Nov",
      as_of: "2026-11-20",
      url: "",
    })
    assert.deepStrictEqual([open?.day, open?.firm, open?.as_of], [null, false, null])
    assert.isNull(expectedReturn(player({ id: 2 })))
  })
})
