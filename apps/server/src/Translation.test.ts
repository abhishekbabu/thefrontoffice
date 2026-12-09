import { assert, describe, it } from "@effect/vitest"
import { Effect } from "effect"
import { network, send } from "./support/Gateway"

/**
 * Every v2 endpoint the Python app answers, and the v1 route it reaches: the
 * old → new table of the contract, as the gateway translates it. The answer
 * is passed on unchecked (`FO_CONTRACT=warn`), so each case is the route alone.
 */
const L2 = "/api/competitions/nba/platforms/yahoo/leagues/L"
const L1 = "/api/competitions/nba-yahoo/leagues/L"

interface Case {
  readonly v2: readonly [method: string, path: string, body?: unknown]
  readonly v1: readonly [method: string, path: string, body?: unknown]
}

const CASES: ReadonlyArray<Case> = [
  { v2: ["GET", "/api/capabilities"], v1: ["GET", "/api/capabilities"] },
  { v2: ["GET", "/api/competitions"], v1: ["GET", "/api/competitions"] },
  { v2: ["GET", "/api/inbox"], v1: ["GET", "/api/inbox"] },
  { v2: ["GET", "/api/pins"], v1: ["GET", "/api/pins"] },
  { v2: ["GET", "/api/settings"], v1: ["GET", "/api/settings"] },
  { v2: ["PATCH", "/api/settings", { values: { A: "1" } }], v1: ["PUT", "/api/settings", { values: { A: "1" } }] },
  { v2: ["GET", "/api/platforms/yahoo/login"], v1: ["GET", "/api/platforms/yahoo/login"] },
  { v2: ["POST", "/api/platforms/yahoo/login"], v1: ["POST", "/api/platforms/yahoo/login"] },
  { v2: ["POST", "/api/platforms/yahoo/session"], v1: ["POST", "/api/platforms/yahoo/session/refresh"] },
  { v2: ["POST", "/api/platforms/yahoo/sync?league=L"], v1: ["POST", "/api/platforms/yahoo/sync?league=L"] },
  { v2: ["GET", "/api/platforms/yahoo/sync"], v1: ["GET", "/api/platforms/yahoo/sync"] },
  { v2: ["GET", "/api/platforms/yahoo/capture"], v1: ["GET", "/api/platforms/yahoo/capture"] },
  { v2: ["GET", "/api/platforms/yahoo/capture/plan"], v1: ["GET", "/api/platforms/yahoo/capture/plan"] },
  { v2: ["POST", "/api/platforms/yahoo/capture", { a: 1 }], v1: ["POST", "/api/platforms/yahoo/capture", { a: 1 }] },
  {
    v2: ["GET", "/api/yahoo/capture/plan?leagues=a,b"],
    v1: ["GET", "/api/platforms/yahoo/capture/plan?leagues=a%2Cb"],
  },
  { v2: ["GET", "/api/competitions/nba/platforms/yahoo/leagues"], v1: ["GET", "/api/competitions/nba-yahoo/leagues"] },
  { v2: ["PUT", `${L2}/pin`], v1: ["POST", "/api/pins", { key: "nba-yahoo", league_id: "L", pinned: true }] },
  { v2: ["GET", `${L2}/untouchables`], v1: ["GET", `${L1}/untouchables`] },
  {
    v2: ["DELETE", `${L2}/untouchables/p`],
    v1: ["POST", `${L1}/untouchables`, { player_id: "p", untouchable: false }],
  },
  { v2: ["GET", `${L2}/watchlist`], v1: ["GET", `${L1}/watchlist`] },
  { v2: ["PUT", `${L2}/watchlist/p`], v1: ["POST", `${L1}/watchlist`, { player_id: "p", watched: true }] },
  {
    v2: ["PUT", `${L2}/items/k`, { decision: "dismiss", fingerprint: "f" }],
    v1: ["POST", `${L1}/items`, { decision: "dismiss", fingerprint: "f", key: "k" }],
  },
  { v2: ["GET", `${L2}/freshness`], v1: ["GET", `${L1}/freshness`] },
  { v2: ["DELETE", `${L2}/cache`], v1: ["POST", `${L1}/refresh`] },
  { v2: ["GET", `${L2}/teams/needs`], v1: ["GET", `${L1}/teams/needs`] },
  { v2: ["GET", `${L2}/teams/managers`], v1: ["GET", `${L1}/teams/managers`] },
  { v2: ["GET", `${L2}/teams/7/roster`], v1: ["GET", `${L1}/teams/7/roster`] },
  { v2: ["GET", `${L2}/teams/me/outlook`], v1: ["GET", `${L1}/outlook`] },
  { v2: ["GET", `${L2}/players?search=al`], v1: ["GET", `${L1}/players?search=al`] },
  { v2: ["GET", `${L2}/players/compare?ids=a&ids=b`], v1: ["GET", `${L1}/compare?ids=a&ids=b`] },
  { v2: ["GET", `${L2}/players/trends`], v1: ["GET", `${L1}/players/trends`] },
  { v2: ["GET", `${L2}/players/p`], v1: ["GET", `${L1}/players/p`] },
  { v2: ["GET", `${L2}/players/p/sections/news`], v1: ["GET", `${L1}/players/p/tabs/news`] },
  { v2: ["GET", `${L2}/players/p/trades?team_id=7`], v1: ["GET", `${L1}/trades/shop?player_id=p&team_id=7`] },
  { v2: ["GET", `${L2}/week`], v1: ["GET", `${L1}/week`] },
  { v2: ["GET", `${L2}/weeks/3`], v1: ["GET", `${L1}/weeks/3`] },
  { v2: ["GET", `${L2}/weeks/3/games`], v1: ["GET", `${L1}/weeks/3/games`] },
  { v2: ["GET", `${L2}/schedule?week=4`], v1: ["GET", `${L1}/grid?week=4`] },
  { v2: ["GET", `${L2}/free-agents?limit=5&ids=a`], v1: ["GET", `${L1}/free-agents?limit=5&ids=a`] },
  { v2: ["GET", `${L2}/free-agents/calls?ids=a`], v1: ["GET", `${L1}/free-agents/calls?ids=a`] },
  {
    v2: ["POST", `${L2}/free-agents/calls`, { player_ids: ["a"] }],
    v1: ["POST", `${L1}/free-agents/calls`, { player_ids: ["a"] }],
  },
  { v2: ["GET", `${L2}/season`], v1: ["GET", `${L1}/season`] },
  { v2: ["GET", `${L2}/season/profile`], v1: ["GET", `${L1}/season/profile`] },
  { v2: ["GET", `${L2}/season/luck`], v1: ["GET", `${L1}/luck`] },
  { v2: ["GET", `${L2}/season/race`], v1: ["GET", `${L1}/race`] },
  { v2: ["GET", `${L2}/accuracy`], v1: ["GET", `${L1}/accuracy`] },
  { v2: ["GET", `${L2}/build`], v1: ["GET", `${L1}/build`] },
  { v2: ["PUT", `${L2}/build`, { punted: ["FG%"] }], v1: ["PUT", `${L1}/build`, { punted: ["FG%"] }] },
  { v2: ["GET", `${L2}/build/buys`], v1: ["GET", `${L1}/build/buy`] },
  { v2: ["GET", `${L2}/moves/made`], v1: ["GET", `${L1}/moves`] },
  { v2: ["GET", `${L2}/moves/suggested`], v1: ["GET", `${L1}/planner`] },
  { v2: ["GET", `${L2}/moves/planned`], v1: ["GET", `${L1}/plans`] },
  {
    v2: ["POST", `${L2}/moves/planned`, { day: "2026-12-01", drop_id: "p" }],
    v1: ["POST", `${L1}/plans`, { day: "2026-12-01", drop_id: "p" }],
  },
  {
    v2: ["PUT", `${L2}/moves/planned/m1`, { day: "2026-12-02", drop_id: "p" }],
    v1: ["PUT", `${L1}/plans/m1`, { day: "2026-12-02", drop_id: "p" }],
  },
  { v2: ["DELETE", `${L2}/moves/planned/m1`], v1: ["DELETE", `${L1}/plans/m1`] },
  { v2: ["GET", `${L2}/trades`], v1: ["GET", `${L1}/trades`] },
  { v2: ["GET", `${L2}/trades/window`], v1: ["GET", `${L1}/trades/window`] },
  { v2: ["GET", `${L2}/trades/made`], v1: ["GET", `${L1}/trades/log`] },
  {
    v2: ["POST", `${L2}/trades/offers`, { team_id: "7", giving_ids: ["a"], receiving_ids: ["b"] }],
    v1: ["POST", `${L1}/trades/offer`, { team_id: "7", giving_ids: ["a"], receiving_ids: ["b"] }],
  },
  {
    v2: ["GET", `${L2}/trades/counters?team_id=7&giving_ids=a&receiving_ids=b`],
    v1: ["GET", `${L1}/trades/offer/counters?team_id=7&giving_ids=a&receiving_ids=b`],
  },
  { v2: ["GET", `${L2}/judgment`], v1: ["GET", `${L1}/judgment`] },
  { v2: ["GET", "/api/chats/c1/turns"], v1: ["GET", "/api/chats/c1"] },
  {
    v2: ["POST", "/api/chats/c1/turns", { message: "Who starts?" }],
    v1: ["POST", "/api/chats/c1/turns", { message: "Who starts?" }],
  },
]

describe("the v1 route each v2 endpoint reaches", () => {
  for (const { v2, v1 } of CASES) {
    const [method, path, body] = v2
    it.effect(`${method} ${path} → ${v1[0]} ${v1[1]}`, () =>
      Effect.gen(function* () {
        const python = network(() => Response.json({}))
        yield* send(
          python.fetch,
          new Request(`http://gateway.test${path}`, {
            method,
            ...(body === undefined
              ? {}
              : { body: JSON.stringify(body), headers: { "content-type": "application/json" } }),
          }),
          { env: { FO_CONTRACT: "warn" } },
        )

        assert.deepStrictEqual(
          python.received.map(({ method, url, body }) => [
            method,
            url.replace("http://127.0.0.1:8000", ""),
            ...(body === "" ? [] : [JSON.parse(body)]),
          ]),
          [v1.length === 3 ? [v1[0], v1[1], v1[2]] : [v1[0], v1[1]]],
        )
      }),
    )
  }
})
