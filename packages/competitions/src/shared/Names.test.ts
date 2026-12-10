import { assert, describe, it } from "@effect/vitest"
import { normalizeName, surname } from "./Names"

describe("names across platforms", () => {
  it("reduces accents, punctuation, hyphens and suffixes to one key", () => {
    assert.strictEqual(normalizeName("Luka Dončić"), "luka doncic")
    assert.strictEqual(normalizeName("Jaren Jackson Jr."), "jaren jackson")
    assert.strictEqual(normalizeName("Karl-Anthony Towns"), "karl anthony towns")
    assert.strictEqual(normalizeName("De'Aaron Fox"), "deaaron fox")
    // Asked again, it answers the same from memory.
    assert.strictEqual(normalizeName("Luka Dončić"), "luka doncic")
  })

  it("names a surname without its generational suffix, and none for no name", () => {
    assert.strictEqual(surname("Michael Porter Jr."), "Porter")
    assert.strictEqual(surname("Brock  Bowers"), "Bowers")
    assert.strictEqual(surname("Jr."), "Jr.")
    assert.strictEqual(surname(""), "")
  })
})
