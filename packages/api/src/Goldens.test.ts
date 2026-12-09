import { assert, describe, it } from "@effect/vitest"
import { Effect, Option, Schema, SchemaIssue } from "effect"
import { readdirSync, readFileSync } from "node:fs"
import { decodeCondition, decodeSuccess, endpointNamed } from "./Contract"
import { ErrorBody } from "./ErrorBody"

/**
 * The Python app's own answers to every GET the contract serves, recorded by
 * `scripts/record_goldens.py` from real leagues with every name and id a
 * token. Each must decode with its v2 endpoint's schema, field for field, or
 * the gateway would refuse it relaying the same answer; a failure names a
 * discrepancy between the contract and the Python models to resolve.
 */
const GOLDENS = new URL("../goldens/", import.meta.url)

const Golden = Schema.Struct({
  recorded_at: Schema.String,
  cases: Schema.Array(Schema.Struct({ endpoint: Schema.String, status: Schema.Number, body: Schema.Unknown })),
})

const goldens = readdirSync(GOLDENS)
  .filter((file) => file.endsWith(".json"))
  .map((file) => ({
    file,
    golden: Schema.decodeUnknownSync(Golden)(JSON.parse(readFileSync(new URL(file, GOLDENS), "utf8"))),
  }))

const format = SchemaIssue.makeFormatterDefault()

/** Why one recorded answer does not read as the contract says, or nothing where it does. */
const discrepancy = (name: string, status: number, body: unknown) =>
  Effect.gen(function* () {
    const endpoint = Option.getOrUndefined(endpointNamed(name))
    if (endpoint === undefined) return `${name}: no such endpoint`
    if (status < 300) {
      const decoded = yield* Effect.result(decodeSuccess(endpoint)(body))
      return decoded._tag === "Success" ? undefined : `${name}: ${format(decoded.failure.issue)}`
    }
    const error = Schema.decodeUnknownOption(ErrorBody)(body)
    if (Option.isNone(error)) return `${name}: ${status} without an ErrorBody`
    return Option.isSome(decodeCondition(endpoint)(body))
      ? undefined
      : `${name}: answers ${error.value.code}, which it does not declare`
  })

describe("the recorded answers", () => {
  it("cover every competition recorded, and something of each", () => {
    assert.isAbove(goldens.length, 1)
    for (const { file, golden } of goldens) assert.isAbove(golden.cases.length, 0, file)
  })

  for (const { file, golden } of goldens) {
    it.effect(`decode with the contract: ${file}`, () =>
      Effect.gen(function* () {
        const found = yield* Effect.forEach(golden.cases, ({ endpoint, status, body }) =>
          discrepancy(endpoint, status, body),
        )
        assert.deepStrictEqual(
          found.filter((line) => line !== undefined),
          [],
        )
      }),
    )
  }
})
