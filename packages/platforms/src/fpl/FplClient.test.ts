import { assert, describe, it } from "@effect/vitest"
import { DateTime, Effect, Layer, Option } from "effect"
import { FetchHttpClient } from "effect/http"
import type { DiskCache } from "../DiskCache"
import { NO_WAIT, RetryPolicy } from "../Retry"
import { FplCache, FplClient } from "./FplClient"

/** A cache holding `entries` (every one fresh), and FPL answering `answer` for anything else. */
const client = (entries: Record<string, unknown>, answer: (url: string) => Response = () => new Response("", { status: 599 })) => {
  const asked: Array<string> = []
  const cache: DiskCache = {
    lookup: (key) =>
      Effect.succeed(
        key in entries ? Option.some({ value: entries[key], storedAt: DateTime.makeUnsafe(0) }) : Option.none(),
      ),
  }
  const fetch = async (input: string | URL | Request) => {
    const url = new Request(input).url
    asked.push(url)
    return answer(url)
  }
  const layer = FplClient.layer.pipe(
    Layer.provide(Layer.succeed(FplCache, cache)),
    Layer.provide(FetchHttpClient.layer),
    Layer.provide(Layer.succeed(FetchHttpClient.Fetch, fetch)),
    Layer.provide(Layer.succeed(RetryPolicy, NO_WAIT)),
  )
  return { asked, layer }
}

const league = (id: number, league_type: string | null = "x") => ({ id, league_type })

describe("FplClient", () => {
  it.effect("reads an entry's classic leagues, then its head-to-head ones, telling invitational from the game's own", () =>
    Effect.gen(function* () {
      const { layer } = client({ entry_7: { id: 7, leagues: { classic: [league(1, "s"), league(2)], h2h: [league(3)] } } })
      const entry = yield* FplClient.use((fpl) => fpl.entry(7)).pipe(Effect.provide(layer))

      assert.deepStrictEqual(entry, {
        entryId: 7,
        leagues: [
          { id: 1, isPrivate: false, isH2h: false },
          { id: 2, isPrivate: true, isH2h: false },
          { id: 3, isPrivate: true, isH2h: true },
        ],
      })
    }))

  it.effect("reads an entry with no leagues listed as in none", () =>
    Effect.gen(function* () {
      const { layer } = client({ entry_7: { id: 7, leagues: null } })
      const entry = yield* FplClient.use((fpl) => fpl.entry(7)).pipe(Effect.provide(layer))

      assert.deepStrictEqual(entry.leagues, [])
    }))

  it.effect("reads a table row's missing fields as Python does: nought and empty", () =>
    Effect.gen(function* () {
      const { layer } = client({
        "standings_leagues-h2h_3": { standings: { results: [{ entry: null, entry_name: null }] } },
        "standings_leagues-classic_2": { standings: null },
      })
      const [h2h, classic] = yield* FplClient.use((fpl) =>
        Effect.all([fpl.standings(3, true), fpl.standings(2, false)]),
      ).pipe(Effect.provide(layer))

      assert.deepStrictEqual(h2h, [{ entry: 0, entryName: "", manager: "" }])
      assert.deepStrictEqual(classic, [])
    }))

  it.effect("names the gameweek the game marks current, and none before the season", () =>
    Effect.gen(function* () {
      const elements = [{}]
      const playing = client({ bootstrap: { events: [{ id: 1 }, { id: 2, is_current: true }], elements } })
      const before = client({ bootstrap: { events: [{ id: 1, is_current: false }], elements } })
      const current = (layer: typeof playing.layer) =>
        FplClient.use((fpl) => fpl.currentGameweek).pipe(Effect.provide(layer))

      assert.deepStrictEqual(yield* current(playing.layer), Option.some({ id: 2, isCurrent: true }))
      assert.deepStrictEqual(yield* current(before.layer), Option.none())
    }))

  it.effect("refuses a catalog with no players in it", () =>
    Effect.gen(function* () {
      const { layer } = client({ bootstrap: { events: [], elements: [] } })
      const error = yield* FplClient.use((fpl) => fpl.currentGameweek).pipe(
        Effect.provide(layer),
        Effect.flip,
      )

      assert.strictEqual(error.code, "error")
      assert.strictEqual(error.detail, "FPL returned no player data.")
    }))

  it.effect("goes to FPL for what is not cached, at the path Python reads", () =>
    Effect.gen(function* () {
      const fpl = client({}, () => Response.json({ standings: { results: [] } }))
      yield* FplClient.use((client) => client.standings(4, false)).pipe(Effect.provide(fpl.layer))

      assert.deepStrictEqual(fpl.asked, ["https://fantasy.premierleague.com/api/leagues-classic/4/standings/"])
    }))

  it.effect("tells an entry FPL does not have from a game that is down, after trying again", () =>
    Effect.gen(function* () {
      const missing = client({}, () => new Response("", { status: 404 }))
      const down = client({}, () => new Response("", { status: 503 }))
      const entry = (layer: typeof missing.layer) =>
        FplClient.use((fpl) => fpl.entry(7)).pipe(Effect.provide(layer), Effect.flip)

      const notFound = yield* entry(missing.layer)
      const unavailable = yield* entry(down.layer)

      assert.strictEqual(notFound.detail, "No FPL entry with id 7.")
      assert.strictEqual(unavailable.code, "platform_unavailable")
      assert.include(unavailable.detail, "HTTP 503")
      assert.strictEqual(down.asked.length, 3)
    }))

  it.effect("refuses an answer in a shape it does not read", () =>
    Effect.gen(function* () {
      const { layer } = client({ "standings_leagues-classic_2": { standings: { results: "none" } } })
      const error = yield* FplClient.use((fpl) => fpl.standings(2, false)).pipe(
        Effect.provide(layer),
        Effect.flip,
      )

      assert.strictEqual(error.code, "error")
      assert.include(error.detail, "standings_leagues-classic_2")
    }))

  it.effect("waits between attempts unless told not to", () =>
    Effect.gen(function* () {
      const policy = yield* RetryPolicy
      assert.strictEqual(policy.times, 2)
    }))
})
