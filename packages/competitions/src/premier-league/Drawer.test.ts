import { assert, describe, it } from "@effect/vitest"
import type { ProjectionLog } from "@fo/domain"
import { type Fpl, FplError } from "@fo/platforms"
import { Effect, Option } from "effect"
import { catalog, fixture, game, gameweek, instant, player } from "../support/Fpl"
import * as Drawer from "./Drawer"

const match = (event: number, fields: Partial<Fpl.PlayerGame> = {}): Fpl.PlayerGame => ({
  event,
  opponent: "LIV",
  home: true,
  points: 2,
  minutes: 90,
  goals: 0,
  assists: 0,
  cleanSheets: 0,
  goalsConceded: 0,
  saves: 0,
  bonus: 0,
  defensiveContribution: 0,
  expectedGoals: 0,
  expectedAssists: 0,
  ...fields,
})

const season = (name: string, fields: Partial<Fpl.PastSeason> = {}): Fpl.PastSeason => ({
  season: name,
  totalPoints: 100,
  minutes: 2000,
  starts: 20,
  goals: 5,
  assists: 3,
  cleanSheets: 4,
  goalsConceded: 10,
  saves: 0,
  bonus: 9,
  expectedGoals: 4.5,
  expectedAssists: 2.25,
  startCost: 55,
  endCost: 60,
  defensiveContribution: 0,
  ...fields,
})

const none: ProjectionLog = { week: () => Effect.succeed(Option.none()), keep: () => Effect.void }

describe("an FPL player's drawer", () => {
  it("reads the underlying numbers each position is scored on, defensive contribution where it pays", () => {
    const labels = (position: string, fields: Partial<Fpl.Player> = {}) =>
      Drawer.underlying(player({ id: 1, position, ...fields }), [match(1, { defensiveContribution: 12 }), match(2, { minutes: 0 })]).map(
        (s) => `${s.label}=${s.value}`,
      )

    assert.deepStrictEqual(labels("GKP", { saves: 30, minutes: 900 }), ["xGC=0.00", "Saves/90=3.0"])
    assert.deepStrictEqual(labels("GKP"), ["xGC=0.00", "Saves/90=0.0"])
    assert.deepStrictEqual(labels("DEF"), ["xG=0.00", "xA=0.00", "xGC=0.00", "DC/90=0.0", "DC 10+=1 of 1"])
    assert.deepStrictEqual(labels("FWD"), ["xG=0.00", "xA=0.00", "xGI=0.00", "DC/90=0.0", "DC 12+=1 of 1"])
  })

  it("says where his price goes next: locked, likely tonight either way, how far to a move, or none due", () => {
    const next = (fields: Partial<Fpl.Player>) => Drawer.priceMove(player({ id: 1, ...fields })).value

    assert.strictEqual(next({ priceLockedUntil: instant("2026-08-22T01:30:00Z") }), "locked until Sat 22 Aug")
    assert.strictEqual(next({ priceTonight: 101 }), "rise likely tonight")
    assert.strictEqual(next({ priceTonight: -100 }), "fall likely tonight")
    assert.strictEqual(next({ priceTonight: 20, priceProgress: -42.5 }), "42% to a fall")
    assert.strictEqual(next({ priceProgress: 63 }), "63% to a rise")
    assert.strictEqual(next({}), "none due")
  })

  it("prices the market: the gameweek's move signed, net transfers signed and grouped", () => {
    const shown = (fields: Partial<Fpl.Player>) => Drawer.market(player({ id: 1, ...fields })).map((s) => [s.value, s.tone])

    assert.deepStrictEqual(shown({ priceChange: 1, transfersIn: 12000, transfersOut: 500 })[1], ["+0.1m", "good"])
    assert.deepStrictEqual(shown({ priceChange: 1, transfersIn: 12000, transfersOut: 500 })[3], ["+11,500", "neutral"])
    assert.deepStrictEqual(shown({ priceChange: -1, transfersOut: 2000 }).map(([value]) => value).slice(1, 4), ["-0.1m", "none due", "-2,000"])
    assert.deepStrictEqual(shown({})[1], ["0.0m", "neutral"])
  })

  it("logs the season newest first, a haul good and a blank he played a warning, a forward read as a midfielder", () => {
    const log = Drawer.gameLog(player({ id: 1, position: "FWD" }), [match(1, { points: 12 }), match(2, { points: 1, home: false }), match(3, { points: 0, minutes: 0 })])

    assert.deepStrictEqual(log?.columns, ["Pts", "Min", "G", "A", "DC", "Bon"])
    assert.deepStrictEqual(log?.rows.map((r) => [r.label, r.tone]), [
      ["GW3 vs LIV", "neutral"],
      ["GW2 at LIV", "warning"],
      ["GW1 vs LIV", "good"],
    ])
    assert.isNull(Drawer.gameLog(player({ id: 1 }), []))
  })

  it("names this season from the last one finished, or plainly where it cannot", () => {
    assert.strictEqual(Drawer.seasonLabel([season("2025/26")]), "2026/27")
    assert.strictEqual(Drawer.seasonLabel([season("2008/09")]), "2009/10")
    assert.strictEqual(Drawer.seasonLabel([]), "This season")
    assert.strictEqual(Drawer.seasonLabel([season("2025")]), "This season")
    assert.strictEqual(Drawer.seasonLabel([season("a/b")]), "This season")
  })

  it("sets this season beside the two before, N/A before a gameweek is over, a keeper's own rows", () => {
    const keeper = Drawer.seasonTable(player({ id: 1, position: "GKP" }), [season("2023/24"), season("2024/25"), season("2025/26")], false)
    const outfield = Drawer.seasonTable(player({ id: 1, position: "DEF", minutes: 1234 }), [], true)

    assert.deepStrictEqual(keeper.columns, ["2026/27", "2025/26", "2024/25"])
    assert.deepStrictEqual(keeper.rows.map((r) => r.label), ["Points", "Per start", "Starts", "Minutes", "Clean sheets", "Conceded", "Saves", "Bonus", "Price"])
    assert.deepStrictEqual(keeper.rows[0]?.values, ["N/A", "100", "100"])
    assert.deepStrictEqual(keeper.rows.at(-1)?.values, ["£5.0m", "£5.5m → £6.0m", "£5.5m → £6.0m"])
    assert.include(outfield.rows.map((r) => r.label), "Def. contribution")
    assert.deepStrictEqual(outfield.rows.find((r) => r.label === "Minutes")?.values, ["1,234"])
  })

  it("lists only the set pieces he is on, or none", () => {
    assert.deepStrictEqual(
      Drawer.setPieces(player({ id: 1, penaltiesOrder: 1, freekicksOrder: 2 })).map((s) => [s.label, s.value, s.tone]),
      [["Penalties", "#1", "good"], ["Free kicks", "#2", "neutral"]],
    )
    assert.deepStrictEqual(Drawer.setPieces(player({ id: 1 })).map((s) => s.value), ["none"])
  })

  it.effect("opens with no log, no club names and no fixtures where they will not load, and no tables past the season", () =>
    Effect.gen(function* () {
      const down = Effect.fail(new FplError({ detail: "down" }))
      const keeper = player({ id: 1, position: "GKP", team: "ARS", status: "d", chanceOfPlaying: 50, news: "Knock", newsAdded: instant("2026-08-20T09:00:00Z") })
      const opened = yield* Drawer.detail(keeper, none).pipe(
        Effect.provide(
          game({
            upcomingGameweek: Effect.succeed(gameweek(3, "2026-08-29T10:00:00Z")),
            gameweeks: Effect.succeed([gameweek(2, "2026-08-22T10:00:00Z", { finished: true }), gameweek(3, "2026-08-29T10:00:00Z")]),
            players: Effect.succeed(catalog(keeper)),
            clubs: down,
            seasonFixtures: down,
            playerSummaries: () => Effect.succeed({ values: new Map(), failures: new Map([[1, new FplError({ detail: "gone" })]]) }),
            fixtures: () => Effect.succeed([fixture(3, "ARS", "LIV")]),
          }),
        ),
      )
      const after = yield* Drawer.detail(player({ id: 2, code: 9 }), none).pipe(
        Effect.provide(
          game({
            upcomingGameweek: Effect.succeed(gameweek(38, "2027-05-20T10:00:00Z")),
            clubs: Effect.succeed(new Map([["ARS", { shortName: "ARS", name: "Arsenal", code: 3 }]])),
          }),
        ),
      )

      assert.deepStrictEqual(opened.groups.map((g) => g.title), ["This week", "Injury", "Underlying", "Market"])
      assert.deepStrictEqual(opened.tables.map((t) => t.title), ["By season"])
      assert.deepStrictEqual([opened.team_name, opened.team_logo_url, opened.image_url, opened.tone, opened.note_date], ["ARS", "", "", "warning", "20 Aug"])
      assert.strictEqual(opened.groups[0]?.stats[0]?.value, "vs LIV (3)")
      assert.deepStrictEqual([after.team_name, after.image_url.endsWith("p9.png"), after.note_date], ["Arsenal", true, ""])
      assert.deepStrictEqual(after.groups[0]?.stats.map((s) => s.label), ["Fixture", "Expected", "Form", "Availability"])
      assert.deepStrictEqual(after.tables.map((t) => t.title), ["Fixtures", "By season"])
    }))
})
