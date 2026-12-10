import { assert, describe, it } from "@effect/vitest"
import { Fpl, FplError } from "@fo/platforms"
import { Effect } from "effect"
import { catalog, fixture, game, gameweek, instant, pick, player, squad } from "../support/Fpl"
import * as Actions from "./Actions"
import {
  armbands,
  bestLineup,
  clubCounts,
  lineupChanges,
  purchasePrices,
  roomAt,
  roster,
  sellingPrice,
} from "./Rules"
import { chipGroup, chipStat, headline, warnings } from "./Week"
import { makeValuation, type Worth } from "./Worth"

/** Fifteen in pick order: a keeper, four defenders, four midfielders and two forwards, then a keeper and three outfield. */
const POSITIONS = ["GKP", "DEF", "DEF", "DEF", "DEF", "MID", "MID", "MID", "MID", "FWD", "FWD", "GKP", "DEF", "MID", "FWD"]
const SQUAD = POSITIONS.map((position, i) => player({ id: i + 1, name: `P${i + 1}`, position, team: `C${i % 5}`, cost: 50 }))

const UPCOMING = gameweek(16, "2026-12-12T13:30:00Z")

const worth = (week: number, fields: Partial<Worth> = {}): Worth => ({
  week,
  horizon: week * 4,
  form: week,
  outlook: week,
  projected: true,
  underlying: null,
  fixtures: [Fpl.opponentOf(fixture(16, "C0", "LIV"), "C0")!],
  availability: 1,
  usage: 1,
  weeks: [],
  ...fields,
})

/** Each player's worth by id; anyone unlisted worth one point. */
const valuation = (worths: Readonly<Record<number, Partial<Worth> & { readonly week: number }>>, weeks = new Map<number, ReadonlyArray<Fpl.Fixture>>()) =>
  makeValuation(new Map([...SQUAD, ...MARKET].map((p) => [p.id, worth(worths[p.id]?.week ?? 1, worths[p.id] ?? {})] as const)), weeks)

const MARKET = [
  player({ id: 20, name: "Star", position: "MID", team: "C9", cost: 60 }),
  player({ id: 21, name: "Striker", position: "FWD", team: "C8", cost: 40 }),
  player({ id: 22, name: "Pricey", position: "DEF", team: "C7", cost: 200 }),
]

const plan = (fields: Partial<Actions.Plan> = {}, picks = squad(POSITIONS.map((_, i) => pick(i + 1, i + 1, { isCaptain: i === 1, isViceCaptain: i === 2 })), { bank: 20 })): Actions.Plan => ({
  roster: roster(picks, catalog(...SQUAD)),
  value: valuation({}),
  upcoming: UPCOMING,
  allowance: 1,
  selling: new Map(),
  market: MARKET,
  chips: [],
  played: [],
  untouchable: new Set(),
  ...fields,
})

describe("the best eleven", () => {
  it("is searched over every legal shape, its keeper on the bench first, its armbands the two worth most", () => {
    const value = valuation({ 12: { week: 3 }, 13: { week: 9 }, 14: { week: 8 }, 6: { week: 10 } })
    const best = bestLineup(SQUAD, value)

    // Every shape totals the same here, so the first legal one stands, as Python's search keeps it.
    assert.strictEqual(best.formation, "3-4-3")
    assert.deepStrictEqual(best.bench.map((p) => p.id)[0], 1)
    assert.deepStrictEqual([best.captain?.id, best.vice?.id], [6, 13])
    assert.strictEqual(best.points, 47)
    assert.deepStrictEqual(armbands([], value), [null, null])
    assert.strictEqual(bestLineup([SQUAD[0]!], value).formation, "")
  })

  it("is reached by swaps like for like first, then across positions, each legal on its own", () => {
    const value = valuation({ 13: { week: 9 }, 14: { week: 8 } })
    const changes = lineupChanges(SQUAD.slice(0, 11), bestLineup(SQUAD, value), value)
    assert.deepStrictEqual(changes.map((c) => [c.start.id, c.drop?.id, c.gain]), [[13, 5, 8], [14, 9, 7], [15, 4, 0]])
  })
})

describe("the game's money", () => {
  it("sells a rise at half, a fall in full, and prices each by the latest transfer outside a Free Hit", () => {
    assert.deepStrictEqual([sellingPrice(75, 78), sellingPrice(75, 72)], [76, 72])
    const transfer = (event: number, cost: number, time: string): Fpl.TransferMade => ({
      elementIn: 1,
      elementInCost: cost,
      elementOut: 9,
      event,
      time: instant(time),
      at: time,
    })
    const prices = purchasePrices(
      [SQUAD[0]!, { ...SQUAD[1]!, startCost: 45 }, SQUAD[2]!],
      [transfer(3, 48, "2026-09-01T00:00:00Z"), transfer(5, 52, "2026-10-01T00:00:00Z"), transfer(7, 60, "2026-11-01T00:00:00Z")],
      [{ name: "freehit", event: 7 }],
    )
    assert.deepStrictEqual([...prices.values()], [52, 45, 50])
    const clubs = clubCounts([...SQUAD.slice(0, 3), { ...SQUAD[0]!, id: 98 }, { ...SQUAD[0]!, id: 99 }])
    assert.isFalse(roomAt(clubs, { ...MARKET[0]!, team: "C0" }, SQUAD[4]!))
  })
})

describe("the gameweek's to-do list", () => {
  it.effect("starts a bench player worth it, urgently over a starter who blanks", () =>
    Effect.sync(() => {
      const worthIt = valuation({ 13: { week: 9 }, 2: { week: 8, fixtures: [] } })
      const blank = valuation({ 13: { week: 9 }, 2: { week: 0, fixtures: [] } })
      const kept = Actions.starts(plan({ value: worthIt }), bestLineup(SQUAD, worthIt), "now")
      const saved = Actions.starts(plan({ value: blank }), bestLineup(SQUAD, blank), "now")
      assert.deepStrictEqual(kept.map((a) => [a.key, a.urgency, a.reason]), [["start:13:5", "soon", "+8.0 pts this gameweek."]])
      assert.deepStrictEqual(saved.map((a) => [a.key, a.urgency, a.reason]), [["start:13:2", "now", "P2: blanks GW16. +9.0 pts this gameweek."]])
    }))

  it("moves the armband to the best captain, and only the vice where the one set will not play", () => {
    const value = valuation({ 6: { week: 10 }, 7: { week: 9 } })
    const best = bestLineup(SQUAD, value)
    const [captain] = Actions.armband(plan({ value }), best, "")
    assert.strictEqual(captain!.title, "Captain P6, vice P7")
    assert.strictEqual(captain!.reason, "P6 10.0 × 2 = 20.0 pts. P2 2.0.")
    assert.strictEqual(captain!.gain?.value, 9)

    const set = squad(POSITIONS.map((_, i) => pick(i + 1, i + 1, { isCaptain: i === 5, isViceCaptain: i === 2 })))
    const doubtful = { ...SQUAD[2]!, chanceOfPlaying: 25 }
    const vice = Actions.armband(plan({ value, roster: roster(set, catalog(...SQUAD.map((p) => (p.id === 3 ? doubtful : p)))) }), best, "")
    assert.strictEqual(vice[0]?.title, "Vice-captain P7")
    assert.deepStrictEqual(Actions.armband(plan({ value }), { ...best, captain: null }, ""), [])

    const none = Actions.armband(plan({ value }, squad(POSITIONS.map((_, i) => pick(i + 1, i + 1)))), best, "")
    assert.strictEqual(none[0]?.urgency, "now")
  })

  it("moves a fit substitute up the bench past one who will not play", () => {
    const value = valuation({ 13: { week: 2, fixtures: [] }, 14: { week: 3 }, 15: { week: 4 } })
    const [moved] = Actions.bench(plan({ value }), new Set(), "")
    assert.strictEqual(moved!.title, "Move P15 to first sub, ahead of P13")
    assert.deepStrictEqual(Actions.bench(plan({ value }), new Set(["13"]), ""), [])
    const blanking = valuation({ 13: { week: 2, fixtures: [] }, 14: { week: 3, fixtures: [] }, 15: { week: 4, fixtures: [] } })
    assert.deepStrictEqual(Actions.bench(plan({ value: blanking }), new Set(), ""), [])
  })

  it("names the transfers worth a free one, a hit only for the eleven, never an untouchable sold", () => {
    const value = valuation({ 20: { week: 5 }, 21: { week: 4 }, 22: { week: 9 } })
    const free = Actions.transfers(plan({ value, allowance: 2 }), bestLineup(SQUAD, value), new Set(), "now")
    assert.deepStrictEqual(free.map((a) => a.key), ["transfer:20:6", "transfer:21:10"])
    assert.strictEqual(free[0]!.reason, "+16.0 pts over GW16-19. Free transfer. Costs £1.0m, £1.0m left.")

    const hit = Actions.transfers(plan({ value, allowance: 0 }), bestLineup(SQUAD, value), new Set(), "now")
    assert.strictEqual(hit[0]!.reason, "+16.0 pts over GW16-19. −4 hit: +12.0 net. Costs £1.0m, £1.0m left.")
    assert.strictEqual(hit.length, 1)

    const kept = Actions.transfers(plan({ value, untouchable: new Set(["6", "7", "8", "9", "14"]) }), bestLineup(SQUAD, value), new Set(), "")
    assert.deepStrictEqual(kept.map((a) => a.key), ["transfer:21:10"])

    const urgent = valuation({ 20: { week: 5 }, 6: { week: 1, fixtures: [] } })
    const [first] = Actions.transfers(plan({ value: urgent, selling: new Map([[6, 60]]) }), bestLineup(SQUAD, urgent), new Set(), "")
    assert.strictEqual(first!.urgency, "now")
    assert.strictEqual(first!.reason, "P6: blanks GW16. +16.0 pts over GW16-19. Free transfer. No cost, £2.0m left.")
  })

  it("reminds of a chip about to expire, with the double or blank it is for", () => {
    const weeks = new Map([
      [16, [fixture(16, "C0", "C1"), fixture(16, "C0", "C2")]],
      [17, [fixture(17, "C3", "C1")]],
    ])
    const chips: ReadonlyArray<Fpl.Chip> = [
      { name: "bboost", startEvent: 2, stopEvent: 17 },
      { name: "freehit", startEvent: 17, stopEvent: 18 },
      { name: "wildcard", startEvent: 2, stopEvent: 16 },
      { name: "3xc", startEvent: 2, stopEvent: 30 },
    ]
    const items = Actions.chips(plan({ chips, value: valuation({}, weeks) }))
    assert.deepStrictEqual(items.map((a) => [a.title, a.urgency, a.reason]), [
      ["Play Bench Boost by GW17", "soon", "Lost unplayed after the GW17 deadline. GW16: double for C0."],
      ["Play Wildcard by GW16", "now", "Lost unplayed after the GW16 deadline."],
    ])
    // A window that opens later is no chip left this gameweek; a Free Hit suits a double as well as a blank.
    const freeHit = Actions.chips(plan({ chips: [{ name: "freehit", startEvent: 2, stopEvent: 17 }], value: valuation({}, weeks) }))
    assert.strictEqual(freeHit[0]?.reason, "Lost unplayed after the GW17 deadline. GW16: double for C0.")
    const single = new Map([[16, [fixture(16, "C0", "C1")]]])
    const blank = Actions.chips(plan({ chips: [{ name: "freehit", startEvent: 2, stopEvent: 17 }], value: valuation({}, single) }))
    assert.strictEqual(blank[0]?.reason, "Lost unplayed after the GW17 deadline. GW16: blank for C2, C3, C4.")
    const built = Actions.build(plan({ chips, value: valuation({}, weeks) }), bestLineup(SQUAD, valuation({})))
    assert.deepStrictEqual(built.map((a) => a.deadline?.locks ?? null).slice(-2), [null, "GW16 deadline"])
  })

  it("puts each player an item moves on the same rows, his price where it is priced", () => {
    const rows = Actions.figures(plan({ value: makeValuation(new Map()) }), { ...SQUAD[0]!, status: "d", chanceOfPlaying: 50 }, new Map())
    assert.deepStrictEqual(rows.map((s) => s.value), ["—", "—", "—", "—", "doubtful 50%", "£5.0m"])
    assert.strictEqual(Actions.trouble(plan(), { ...SQUAD[0]!, status: "i", chanceOfPlaying: null, news: "" }), "injured")
  })
})

describe("the gameweek in focus's header", () => {
  it("warns of a blank and a double, and of points left on the bench", () => {
    const fixtures = new Map([
      ["ARS", []],
      ["LIV", [Fpl.opponentOf(fixture(16, "LIV", "CHE"), "LIV")!, Fpl.opponentOf(fixture(16, "MUN", "LIV"), "LIV")!]],
      ["MCI", [Fpl.opponentOf(fixture(16, "MCI", "CHE"), "MCI")!]],
    ])
    assert.deepStrictEqual(warnings(fixtures).map((s) => [s.label, s.value]), [
      ["ARS", "blank gameweek"],
      ["LIV", "double gameweek — vs CHE (3), at MUN (3)"],
    ])
    const value = valuation({})
    const best = bestLineup(SQUAD, value)
    const stats = headline(squad([], { bank: 8 }), 0, best, best.points - 1, UPCOMING, value)
    assert.deepStrictEqual(stats.map((s) => s.value), ["Sat 12 Dec, 13:30 UTC", "11.0 · best 12.0 pts", "P1 2.0 · vice P10", "£0.8m", "0"])
    const level = headline(squad([]), 1, { ...best, captain: null }, best.points, UPCOMING, value)
    assert.deepStrictEqual(level.map((s) => s.label), ["Deadline", "Lineup", "Bank", "Free transfers"])
  })

  it("reads each chip's window as available, played, to come or expired", () => {
    const first: Fpl.Chip = { name: "wildcard", startEvent: 2, stopEvent: 19 }
    const second: Fpl.Chip = { name: "wildcard", startEvent: 20, stopEvent: 38 }
    const spent = (a: number | null, b: number | null) => new Map([[first, a], [second, b]])
    assert.strictEqual(chipStat([first, second], spent(null, null), 10).value, "available until GW19")
    assert.strictEqual(chipStat([first, second], spent(5, null), 10).value, "played GW5 · again from GW20")
    assert.strictEqual(chipStat([first, second], spent(5, null), 1).value, "from GW2")
    assert.strictEqual(chipStat([first, second], spent(null, null), 25).value, "available until GW38 · one expired unplayed")
    assert.strictEqual(chipStat([first, second], spent(5, 30), 39).value, "played GW30")
    assert.strictEqual(chipStat([first, second], spent(5, null), 39).value, "expired")
  })

  it.effect("notes the chips available and when this half's expire; none where they will not load", () =>
    Effect.gen(function* () {
      const chips: ReadonlyArray<Fpl.Chip> = [
        { name: "wildcard", startEvent: 2, stopEvent: 19 },
        { name: "wildcard", startEvent: 20, stopEvent: 38 },
      ]
      const found = yield* chipGroup(7, 10).pipe(
        Effect.provide(game({ chips: Effect.succeed(chips), gameweeks: Effect.succeed([gameweek(19, "2026-12-30T18:30:00Z")]) })),
      )
      assert.strictEqual(found?.note, "1 available · this half's expire at the GW19 deadline, Wed 30 Dec, 18:30 UTC")
      assert.isNull(yield* chipGroup(7, 10).pipe(Effect.provide(game())))
      const down = yield* chipGroup(7, 10).pipe(Effect.provide(game({ chips: Effect.fail(new FplError({ detail: "down" })) })))
      assert.isNull(down)
    }))
})
