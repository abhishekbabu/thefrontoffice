import { Golden } from "@fo/api"
import { assert, describe, it } from "@effect/vitest"
import { Effect, Option } from "effect"
import { recordedAt, sets } from "./support/Fpl"
import { network, send } from "./support/Gateway"

/**
 * The Python app's own answers to every FPL read this server serves, recorded
 * by `scripts/record_fpl_goldens.py` over the fixture caches beside them
 * (every manager, team and league a stand-in), at a clock it froze: one
 * fixture a set of cases. Each is asked of this server over the same caches at
 * the same instant, offline, and must come back the same: object keys in any
 * order, numbers within the migration's tolerance, every string exact.
 */
const json = (response: Response) => Effect.promise((): Promise<unknown> => response.json())

const url = (path: string, query: Readonly<Record<string, string | ReadonlyArray<string>>>) => {
  const search = new URLSearchParams(
    Object.entries(query).flatMap(([name, value]) => (typeof value === "string" ? [[name, value] as [string, string]] : value.map((item): [string, string] => [name, item]))),
  ).toString()
  return `http://gateway.test${path}${search === "" ? "" : `?${search}`}`
}

describe.each(sets)("the Premier League's %s, answered here as the Python app answered them", (set) => {
  const { golden, setup } = recordedAt(set)
  for (const { endpoint, path, query, status, body } of golden.cases) {
    it.effect(`${endpoint} ${path.split("/leagues")[1] ?? "/leagues"} ${JSON.stringify(query)}`, () =>
      Effect.gen(function* () {
        const offline = network(() => new Response("", { status: 599 }))
        const response = yield* send(offline.fetch, new Request(url(path, query)), setup)
        const answered = yield* json(response)

        assert.strictEqual(response.status, status)
        const parted = Golden.firstDifference(answered, body)
        assert.isTrue(
          Option.isNone(parted),
          Option.match(parted, { onNone: () => "", onSome: (d) => `${d.path}: ${JSON.stringify(d.left)} vs Python ${JSON.stringify(d.right)}` }),
        )
        assert.deepStrictEqual(offline.received, [])
      }),
    )
  }
})
