import { assert, describe, it } from "@effect/vitest"
import { createHash } from "node:crypto"
import { sha512 } from "./Sha512"

const hex = (bytes: Uint8Array) => Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("")

const text = (value: string) => new TextEncoder().encode(value)

describe("sha512", () => {
  it("matches FIPS 180-4's own example", () => {
    assert.strictEqual(
      hex(sha512(text("abc"))),
      "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f",
    )
  })

  // Lengths either side of each padding boundary: 111 bytes fit one block with
  // the length, 112 need a second, 128 fill one exactly.
  it("matches the platform's digest at every length a block boundary turns on", () => {
    for (const length of [0, 1, 55, 111, 112, 127, 128, 129, 239, 240, 300]) {
      const message = text("é".repeat(length)).slice(0, length)
      assert.strictEqual(hex(sha512(message)), createHash("sha512").update(message).digest("hex"), `length ${length}`)
    }
  })
})
