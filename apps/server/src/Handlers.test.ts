import { ErrorBody } from "@fo/api"
import { assert, describe, it } from "@effect/vitest"
import { Effect, Schema } from "effect"
import { readFileSync } from "node:fs"
import { network, refused, type Received, send } from "./support/Gateway"

/** A recorded answer of the Python app's (`packages/api/goldens/`), to answer as it would. */
const golden = (endpoint: string, file = "nba-yahoo"): unknown => {
  const recorded = JSON.parse(
    readFileSync(new URL(`../../../packages/api/goldens/${file}.json`, import.meta.url), "utf8"),
  )
  const found = (recorded.cases as Array<{ endpoint: string; status: number; body: unknown }>).find(
    (each) => each.endpoint === endpoint && each.status === 200,
  )
  if (found === undefined) throw new Error(`No recorded ${endpoint}`)
  return found.body
}

const L = "http://gateway.test/api/competitions/nba/platforms/yahoo/leagues/478.l.1"
const V1 = "http://127.0.0.1:8000/api/competitions/nba-yahoo/leagues/478.l.1"

const json = (response: Response) => Effect.promise((): Promise<unknown> => response.json())

const errorBody = (response: Response) => Effect.flatMap(json(response), Schema.decodeUnknownEffect(ErrorBody))

/** The Python app, answering every request with `body` at `status`. */
const python = (body: unknown, status = 200) => network(() => Response.json(body, { status }))

const sent = (received: ReadonlyArray<Received>) =>
  received.map(({ method, url, body }) => [method, url, body === "" ? undefined : JSON.parse(body)])

const request = (path: string, init?: RequestInit) => new Request(`${L}${path}`, init)

describe("a v2 endpoint the Python app still answers", () => {
  it.effect("reaches its v1 route under the flat key, and answers what Python said", () =>
    Effect.gen(function* () {
      const teams = golden("league.teams")
      const upstream = python(teams)
      const response = yield* send(upstream.fetch, request("/teams"))

      assert.strictEqual(response.status, 200)
      assert.deepStrictEqual(yield* json(response), teams)
      assert.deepStrictEqual(sent(upstream.received), [["GET", `${V1}/teams`, undefined]])
    }),
  )

  it.effect("reads `me` as your own team's v1 route, and anybody else's under teams/", () =>
    Effect.gen(function* () {
      const upstream = python([])
      yield* send(upstream.fetch, request("/teams/me/roster?sort=Proj&descending=false"))
      yield* send(upstream.fetch, request("/teams/7/outlook"), { env: { FO_CONTRACT: "warn" } })

      assert.deepStrictEqual(
        upstream.received.map(({ url }) => url),
        [`${V1}/roster?sort=Proj&descending=false`, `${V1}/teams/7/outlook`],
      )
    }),
  )

  it.effect("marks and clears a player as the v1 POST with its flag", () =>
    Effect.gen(function* () {
      const upstream = python({ player_ids: ["p1"] })
      const marked = yield* send(upstream.fetch, request("/untouchables/p1", { method: "PUT" }))
      yield* send(upstream.fetch, request("/watchlist/p2", { method: "DELETE" }))

      assert.deepStrictEqual(yield* json(marked), { player_ids: ["p1"] })
      assert.deepStrictEqual(sent(upstream.received), [
        ["POST", `${V1}/untouchables`, { player_id: "p1", untouchable: true }],
        ["POST", `${V1}/watchlist`, { player_id: "p2", watched: false }],
      ])
    }),
  )

  it.effect("pins a league as v1's pin of its key and id", () =>
    Effect.gen(function* () {
      const upstream = python({ leagues: [] })
      yield* send(upstream.fetch, request("/pin", { method: "DELETE" }))

      assert.deepStrictEqual(sent(upstream.received), [
        ["POST", "http://127.0.0.1:8000/api/pins", { key: "nba-yahoo", league_id: "478.l.1", pinned: false }],
      ])
    }),
  )

  it.effect("answers a create at 201, as the contract declares, though Python says 200", () =>
    Effect.gen(function* () {
      const response = yield* send(python({ chat_id: "c1" }).fetch, request("/chats", { method: "POST" }))

      assert.strictEqual(response.status, 201)
      assert.deepStrictEqual(yield* json(response), { chat_id: "c1" })
    }),
  )

  it.effect("answers a judgment with the judgment as kept, not v1's bare report", () =>
    Effect.gen(function* () {
      const judgment = golden("judgment.latest")
      const upstream = network(({ method }) => Response.json(method === "POST" ? { situation: "ignored" } : judgment))
      const response = yield* send(upstream.fetch, request("/judgment", { method: "POST" }))

      assert.deepStrictEqual(yield* json(response), judgment)
      assert.deepStrictEqual(
        upstream.received.map(({ method, url }) => [method, url]),
        [
          ["POST", `${V1}/judgment`],
          ["GET", `${V1}/judgment`],
        ],
      )
    }),
  )

  it.effect("asks a day by its date, or v1's own default", () =>
    Effect.gen(function* () {
      const upstream = python({})
      yield* send(upstream.fetch, request("/weeks/7/days/2026-12-01"), { env: { FO_CONTRACT: "warn" } })
      yield* send(upstream.fetch, request("/weeks/7/days/default"), { env: { FO_CONTRACT: "warn" } })

      assert.deepStrictEqual(
        upstream.received.map(({ url }) => url),
        [`${V1}/weeks/7/day?day=2026-12-01`, `${V1}/weeks/7/day`],
      )
    }),
  )

  it.effect("names a competition's platforms from the list of every entry, and no competition as unknown", () =>
    Effect.gen(function* () {
      const entries = golden("system.competitions", "system") as ReadonlyArray<{ readonly competition: string }>
      const upstream = python(entries)
      // Recorded with every string a token: the first entry's competition, whatever it reads.
      const first = entries[0]?.competition ?? ""
      const nba = yield* send(upstream.fetch, new Request(`http://gateway.test/api/competitions/${first}/platforms`))
      const unknown = yield* send(upstream.fetch, new Request("http://gateway.test/api/competitions/cricket/platforms"))

      assert.deepStrictEqual(
        yield* json(nba),
        entries.filter(({ competition }) => competition === first),
      )
      assert.strictEqual(unknown.status, 404)
      assert.strictEqual((yield* errorBody(unknown)).code, "unknown_competition")
    }),
  )
})

describe("a failure the Python app answers", () => {
  it.effect("is the condition it names, at the contract's status", () =>
    Effect.gen(function* () {
      const body = { detail: "Yahoo is not configured.", code: "not_configured", remedy: null }
      const response = yield* send(python(body, 400).fetch, request("/week"))

      assert.strictEqual(response.status, 409)
      assert.deepStrictEqual(yield* json(response), body)
    }),
  )

  it.effect("is passed on as Python sent it where the endpoint declares no such condition", () =>
    Effect.gen(function* () {
      const body = { detail: "Trades are closed.", code: "trading_closed", remedy: null }
      const response = yield* send(python(body, 418).fetch, request("/week"))

      assert.strictEqual(response.status, 418)
      assert.deepStrictEqual(yield* json(response), body)
    }),
  )

  it.effect("is passed on as sent where it is no ErrorBody at all", () =>
    Effect.gen(function* () {
      const upstream = network(() => new Response("Internal Server Error", { status: 500 }))
      const response = yield* send(upstream.fetch, request("/week"))

      assert.strictEqual(response.status, 500)
      assert.strictEqual(yield* Effect.promise(() => response.text()), "Internal Server Error")
    }),
  )

  it.effect("says the Python app is down when it does not answer", () =>
    Effect.gen(function* () {
      const response = yield* send(refused, request("/week"))

      assert.strictEqual(response.status, 503)
      assert.strictEqual((yield* errorBody(response)).code, "platform_unavailable")
    }),
  )
})

describe("a step of a translation that fails", () => {
  it.effect("passes Python's own failure of a competition list on, as sent", () =>
    Effect.gen(function* () {
      const body = { detail: "Nothing configured.", code: "not_configured", remedy: null }
      const response = yield* send(
        python(body, 409).fetch,
        new Request("http://gateway.test/api/competitions/nba/platforms"),
      )

      assert.strictEqual(response.status, 409)
    }),
  )

  it.effect("says the Python app is down when the read after a judgment gets no answer", () =>
    Effect.gen(function* () {
      let calls = 0
      const flaky = async () => {
        calls += 1
        return calls === 1 ? Response.json({}) : refused()
      }
      const response = yield* send(flaky, request("/judgment", { method: "POST" }))

      assert.strictEqual(response.status, 503)
    }),
  )

  it.effect("reads a body that says it is JSON and is not as the text it is", () =>
    Effect.gen(function* () {
      const upstream = network(
        () => new Response("{oops", { status: 502, headers: { "content-type": "application/json" } }),
      )
      const response = yield* send(upstream.fetch, request("/week"))

      assert.strictEqual(response.status, 502)
      assert.strictEqual(yield* Effect.promise(() => response.text()), "{oops")
    }),
  )
})

describe("an answer the contract does not read", () => {
  it.effect("is a 500 saying where it differs, by default", () =>
    Effect.gen(function* () {
      const response = yield* send(python([{ team_id: 7 }]).fetch, request("/teams"))
      const body = yield* errorBody(response)

      assert.strictEqual(response.status, 500)
      assert.include(body.detail, "GET /api/competitions/:competition/platforms/:platform/leagues/:league_id/teams")
      assert.include(body.detail, "team_id")
    }),
  )

  it.effect("is passed on as Python sent it with FO_CONTRACT=warn", () =>
    Effect.gen(function* () {
      const response = yield* send(python([{ team_id: 7 }]).fetch, request("/teams"), { env: { FO_CONTRACT: "warn" } })

      assert.strictEqual(response.status, 200)
      assert.deepStrictEqual(yield* json(response), [{ team_id: 7 }])
    }),
  )
})

describe("a request the contract refuses", () => {
  it.effect("is invalid_request (422) before anything reaches Python", () =>
    Effect.gen(function* () {
      const upstream = python({})
      const response = yield* send(upstream.fetch, request("/weeks/seven"))

      assert.strictEqual(response.status, 422)
      assert.strictEqual((yield* errorBody(response)).code, "invalid_request")
      assert.deepStrictEqual(upstream.received, [])
    }),
  )
})

describe("the sync bookmark's routes", () => {
  it.effect("reach Python whole, a repeated `leagues` joined as the one list v1 reads", () =>
    Effect.gen(function* () {
      const upstream = network(() =>
        Response.json({ steps: [], done: true }, { headers: { "access-control-allow-origin": "https://yahoo.test" } }),
      )
      const response = yield* send(
        upstream.fetch,
        new Request("http://gateway.test/api/platforms/yahoo/capture/plan?leagues=a&leagues=b,c", {
          headers: { origin: "https://yahoo.test" },
        }),
      )

      assert.strictEqual(response.headers.get("access-control-allow-origin"), "https://yahoo.test")
      assert.deepStrictEqual(
        upstream.received.map(({ url, headers }) => [url, headers.get("origin")]),
        [["http://127.0.0.1:8000/api/platforms/yahoo/capture/plan?leagues=a%2Cb%2Cc", "https://yahoo.test"]],
      )
    }),
  )

  it.effect("leave the browser's preflight to the Python app, Private Network Access and all", () =>
    Effect.gen(function* () {
      const upstream = network(
        () =>
          new Response(null, {
            status: 204,
            headers: {
              "access-control-allow-origin": "https://basketball.fantasysports.yahoo.com",
              "access-control-allow-private-network": "true",
            },
          }),
      )
      for (const path of ["/api/platforms/yahoo/capture", "/api/yahoo/capture"]) {
        const response = yield* send(
          upstream.fetch,
          new Request(`http://gateway.test${path}`, {
            method: "OPTIONS",
            headers: {
              origin: "https://basketball.fantasysports.yahoo.com",
              "access-control-request-method": "POST",
              "access-control-request-private-network": "true",
            },
          }),
        )

        assert.strictEqual(response.status, 204, path)
        assert.strictEqual(response.headers.get("access-control-allow-private-network"), "true", path)
      }
      assert.deepStrictEqual(
        upstream.received.map(({ method, url, headers }) => [method, url, headers.get("access-control-request-private-network")]),
        [
          ["OPTIONS", "http://127.0.0.1:8000/api/platforms/yahoo/capture", "true"],
          ["OPTIONS", "http://127.0.0.1:8000/api/yahoo/capture", "true"],
        ],
      )
    }))

  it.effect("hand a capture over unread, at an older bookmark's path too", () =>
    Effect.gen(function* () {
      const upstream = python({ stored: 1 })
      yield* send(
        upstream.fetch,
        new Request("http://gateway.test/api/yahoo/capture", { method: "POST", body: '{"profile":{}}' }),
      )

      assert.deepStrictEqual(sent(upstream.received), [
        ["POST", "http://127.0.0.1:8000/api/platforms/yahoo/capture", { profile: {} }],
      ])
    }),
  )
})

describe("the contract's own pages", () => {
  it.effect("serves its OpenAPI document, the bookmark's legacy paths left out", () =>
    Effect.gen(function* () {
      const response = yield* send(refused, new Request("http://gateway.test/api/openapi.json"))
      const spec = (yield* json(response)) as { readonly paths: Readonly<Record<string, unknown>> }

      assert.strictEqual(response.status, 200)
      assert.property(spec.paths, "/api/competitions/{competition}/platforms/{platform}/leagues/{league_id}/week")
      assert.notProperty(spec.paths, "/api/yahoo/capture")
    }),
  )
})
