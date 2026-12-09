import { ErrorCode, type Failure } from "@fo/domain"
import { assert, describe, it } from "@effect/vitest"
import { Option, Schema } from "effect"
import { Api } from "./Api"
import { decodeCondition, endpointNamed, endpointsOf, statusOf, successStatus } from "./Contract"
import * as Errors from "./Errors"

/** Each condition's status, as `STATUS` in `web/api.py` gives it. */
const STATUS: Readonly<Record<string, number>> = {
  not_found: 404,
  unknown_competition: 404,
  chat_expired: 404,
  unsupported: 404,
  trading_closed: 409,
  subject_gone: 409,
  item_decision: 409,
  not_configured: 409,
  login_required: 409,
  session_expired: 409,
  capture_required: 409,
  access_not_approved: 409,
  ai_unavailable: 409,
  ai_key_invalid: 409,
  invalid_request: 422,
  unknown_setting: 422,
  ai_quota: 429,
  settings_unwritable: 500,
  cache_unwritable: 500,
  ai_failed: 502,
  platform_error: 502,
  platform_unavailable: 503,
}

const remedy = { action: "retry", label: "Try again", url: "", platform: "", command: "" } as const

const conditions: ReadonlyArray<readonly [string, Schema.Codec<Failure, unknown>]> = Object.entries(Errors.BY_CODE)

describe("each condition on the wire", () => {
  it("is every code a request can raise: all of them but the bare `error`", () => {
    assert.deepStrictEqual(
      conditions.map(([code]) => code).sort(),
      ErrorCode.literals.filter((code) => code !== "error").sort(),
    )
  })

  for (const [code, schema] of conditions) {
    it(`reads ${code} from an ErrorBody into its class and writes it back, at ${STATUS[code]}`, () => {
      const body = { detail: `Said for ${code}.`, code, remedy }
      const error = Schema.decodeUnknownSync(schema)(body)

      assert.strictEqual(error.code, code)
      assert.strictEqual(error.detail, body.detail)
      assert.deepStrictEqual(Schema.encodeUnknownSync(schema)(error), body)
      assert.strictEqual(statusOf(schema), STATUS[code])
    })
  }
})

describe("reading an answer against the contract", () => {
  const shop = Option.getOrThrow(endpointNamed("players.shop"))

  it("finds a condition the endpoint or the middleware in front of it declares, and only those", () => {
    const declared = (code: string) => Option.isSome(decodeCondition(shop)({ detail: "x", code, remedy: null }))

    assert.deepStrictEqual(
      ["trading_closed", "unsupported", "unknown_competition", "session_expired", "invalid_request", "ai_quota"].map(
        declared,
      ),
      [true, true, true, true, true, false],
    )
  })

  it("names no endpoint that is not one", () => {
    assert.isTrue(Option.isNone(endpointNamed("players.nothing")))
    assert.isTrue(Option.isNone(endpointNamed("nothing")))
  })

  it("lists every endpoint of the API, each answering 200 unless it creates or starts something", () => {
    const statuses = new Map(endpointsOf(Api).map((each) => [`${each.method} ${each.path}`, successStatus(each)]))

    assert.isAbove(statuses.size, 60)
    assert.strictEqual(
      statuses.get("POST /api/competitions/:competition/platforms/:platform/leagues/:league_id/chats"),
      201,
    )
    assert.strictEqual(statuses.get("POST /api/platforms/:platform/sync"), 202)
    assert.strictEqual(statuses.get("GET /api/health"), 200)
  })
})
