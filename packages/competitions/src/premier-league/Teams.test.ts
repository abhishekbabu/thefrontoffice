import { FplClient, type TableRow } from "@fo/platforms"
import { assert, describe, it } from "@effect/vitest"
import { Effect, Layer, Option } from "effect"
import { teams } from "./Teams"

const MINE = 10

/** FPL as a fake: the entry in leagues 1 (classic) and 2 (head-to-head), `rows` in each table, `gameweek` current. */
const fpl = (rows: ReadonlyArray<TableRow>, gameweek: Option.Option<number> = Option.some(14)) => {
  const read: Array<string> = []
  const layer = Layer.succeed(FplClient, {
    entry: (entryId) =>
      Effect.succeed({
        entryId,
        leagues: [
          { id: 1, isPrivate: true, isH2h: false },
          { id: 2, isPrivate: true, isH2h: true },
        ],
      }),
    standings: (leagueId, isH2h) => Effect.sync(() => (read.push(`${leagueId}:${isH2h ? "h2h" : "classic"}`), rows)),
    currentGameweek: Effect.sync(() => (read.push("gameweeks"), Option.map(gameweek, (id) => ({ id, isCurrent: true })))),
  })
  return { read, layer }
}

const row = (entry: number, entryName: string): TableRow => ({ entry, entryName, manager: `Manager ${entry}` })

describe("an FPL mini-league's teams", () => {
  it.effect("lists yours first, then the rest by name, whatever its case", () =>
    Effect.gen(function* () {
      const { layer } = fpl([row(3, "zebra"), row(MINE, "Yours"), row(4, "Apple"), row(5, "banana")])
      const found = yield* teams(MINE, "1").pipe(Effect.provide(layer))

      assert.deepStrictEqual(found.map((team) => team.name), ["Yours", "Apple", "banana", "zebra"])
      assert.deepStrictEqual(found.map((team) => team.is_mine), [true, false, false, false])
    }))

  // U+FF5A sorts before U+1F600 by code point, as Python compares; by UTF-16
  // unit, as JavaScript's `<` does, the emoji's surrogate pair comes first.
  it.effect("orders names by code point, as Python does, not by UTF-16 unit", () =>
    Effect.gen(function* () {
      const { layer } = fpl([row(3, "😀 United"), row(4, "ｚ United"), row(5, "ｚ")])
      const found = yield* teams(MINE, "2").pipe(Effect.provide(layer))

      assert.deepStrictEqual(found.map((team) => team.name), ["ｚ", "ｚ United", "😀 United"])
    }))

  it.effect("addresses each team's page at the gameweek being played, or the first before the season", () =>
    Effect.gen(function* () {
      const playing = yield* teams(MINE, "1").pipe(Effect.provide(fpl([row(3, "a")]).layer))
      const before = yield* teams(MINE, "1").pipe(Effect.provide(fpl([row(3, "a")], Option.none()).layer))

      assert.strictEqual(playing[0]?.url, "https://fantasy.premierleague.com/entry/3/event/14")
      assert.strictEqual(before[0]?.url, "https://fantasy.premierleague.com/entry/3/event/1")
      assert.deepStrictEqual(
        playing.map(({ team_id, detail }) => [team_id, detail]),
        [["3", "Manager 3"]],
      )
    }))

  it.effect("reads the head-to-head table for a head-to-head league", () =>
    Effect.gen(function* () {
      const { read, layer } = fpl([row(3, "a")])
      yield* teams(MINE, "2").pipe(Effect.provide(layer))

      assert.deepStrictEqual(read, ["2:h2h", "gameweeks"])
    }))

  it.effect("has no teams for a league that is none of the entry's, nor asks for a table", () =>
    Effect.gen(function* () {
      const { read, layer } = fpl([row(3, "a")])

      assert.deepStrictEqual(yield* teams(MINE, "99").pipe(Effect.provide(layer)), [])
      assert.deepStrictEqual(read, [])
    }))

  it.effect("asks nothing more of a league with an empty table", () =>
    Effect.gen(function* () {
      const { read, layer } = fpl([])

      assert.deepStrictEqual(yield* teams(MINE, "1").pipe(Effect.provide(layer)), [])
      assert.deepStrictEqual(read, ["1:classic"])
    }))
})
