import { assert, describe, it } from "@effect/vitest"
import { readFileSync } from "node:fs"
import { ErrorCode } from "./ErrorCode"

/** The codes `domain/errors.py` declares, read from its `ErrorCode = Literal[...]`. */
const pythonCodes = () => {
  const source = readFileSync(new URL("../../../src/thefrontoffice/domain/errors.py", import.meta.url), "utf8")
  const literal = /^ErrorCode = Literal\[(?<body>[^\]]*)\]/m.exec(source)?.groups?.["body"] ?? ""
  return [...literal.matchAll(/"([a-z_]+)"/g)].map((match) => match[1])
}

describe("ErrorCode", () => {
  // While both servers answer, a code one adds must reach the other, or a body
  // the Python app writes fails to decode here.
  it("names exactly the codes the Python app does", () => {
    assert.deepStrictEqual([...ErrorCode.literals], pythonCodes())
  })
})
