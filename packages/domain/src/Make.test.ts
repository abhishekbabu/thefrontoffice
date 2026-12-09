import { assert, describe, it } from "@effect/vitest"
import * as Make from "./Make"

describe("the models as a provider builds them", () => {
  it("gives a card every default and computes the columns it renders as more than text", () => {
    const card = Make.playerCard({
      player_id: "1",
      club: "ARS",
      columns: { Player: "Saka", Status: "", Slot: "XI", Form: "Hot", Price: "£9.0m", Trade: "", Call: "", Opponent: "", "G left": "", Value: "" },
    })

    assert.deepStrictEqual(card.roles, {
      Player: "player",
      Status: "status",
      Slot: "slot",
      Form: "market",
      Trade: "market",
      Call: "market",
      Opponent: "opponent",
      "G left": "games",
      Value: "value",
    })
    assert.deepStrictEqual(
      [card.values, card.ruled_out, card.lineup, card.folded, card.folded_over, card.dependences, card.helps, card.as_of],
      [{}, false, null, [], "", [], [], null],
    )
  })

  it("reads a Form with a number behind it as the competition's own figure, not a call", () => {
    const card = Make.playerCard({ player_id: "1", club: "ARS", columns: { Form: "5.5" }, values: { Form: 5.5 } })
    assert.deepStrictEqual(card.roles, {})
    assert.deepStrictEqual(Make.playerCard({ player_id: "2", club: "LIV" }).columns, {})
  })

  it("labels and tones each kind of move budget as the page says it", () => {
    const said = (budget: Parameters<typeof Make.moveBudget>[0]) => {
      const found = Make.moveBudget(budget)
      return [found.label, found.tone]
    }
    assert.deepStrictEqual(said({ kind: "adds", amount: 2, limit: 3 }), ["2 of 3 adds left", "neutral"])
    assert.deepStrictEqual(said({ kind: "adds", amount: 0 }), ["0 adds left", "warning"])
    assert.deepStrictEqual(said({ kind: "faab", amount: 37 }), ["$37 FAAB", "neutral"])
    assert.deepStrictEqual(said({ kind: "priority", amount: 0 }), ["Waiver #0", "neutral"])
    assert.deepStrictEqual(said({ kind: "transfers", amount: 1, hit: 4 }), ["1 FT, next −4", "neutral"])
    assert.deepStrictEqual(said({ kind: "transfers", amount: 2 }), ["2 FT", "neutral"])
    assert.deepStrictEqual(said({ kind: "transfers", amount: 1, chip: "Wildcard" }), ["Wildcard: unlimited FT", "good"])
    assert.deepStrictEqual(said({ kind: "chips", amount: 2, chips: ["Free Hit", "Bench Boost"] }), ["Chips: Free Hit, Bench Boost", "neutral"])
    assert.deepStrictEqual(Make.moveBudget({ kind: "faab", amount: 1 }), {
      kind: "faab",
      amount: 1,
      limit: null,
      hit: 0,
      chip: null,
      chips: [],
      label: "$1 FAAB",
      tone: "neutral",
    })
  })

  it("fills every other model's defaults, and keeps what is given", () => {
    assert.deepStrictEqual(Make.stat({ label: "Bank", value: "£1.0m" }), {
      label: "Bank",
      value: "£1.0m",
      tone: "neutral",
      url: "",
      better: null,
      hint: "",
    })
    assert.deepStrictEqual(Make.statGroup({ title: "Chips" }), { title: "Chips", stats: [], note: "", tab: "" })
    assert.deepStrictEqual(Make.expectedReturn({ firm: false, source: "FPL" }), {
      day: null,
      firm: false,
      source: "FPL",
      status: "",
      word: "",
      as_of: null,
      url: "",
    })
    assert.deepStrictEqual(Make.roleTeammate({ name: "A" }), { name: "A", player_id: "", position: "", status: "", expected_return: null })
    assert.deepStrictEqual(Make.playerRef({ player_id: "1", name: "A", detail: "MID" }), { player_id: "1", name: "A", detail: "MID" })
    assert.deepStrictEqual(Make.leagueRef({ league_id: "1", name: "L" }), { league_id: "1", name: "L", detail: "", url: "", public: false })
    assert.deepStrictEqual(Make.freshness({ session: "live" }), {
      session: "live",
      as_of: null,
      synced_at: null,
      stale: 0,
      stale_reads: [],
      sync_due: false,
      renews: false,
      syncs: false,
    })
    const page = Make.playerPage({ players: [], total: 0, offset: 0, limit: 50 })
    assert.deepStrictEqual([page.positions, page.views, page.hints, page.budget, page.watchable, page.picks, page.punted], [[], [], {}, [], false, [], []])
    const dependence = Make.roleDependence({ direction: "leans", teammates: [], back: true, measure: "pts", label: "L", figures: "F" })
    assert.deepStrictEqual([dependence.without, dependence.games, dependence.alongside, dependence.alongside_games, dependence.tone], [null, 0, null, 0, "neutral"])
  })

  it("keeps every field a provider does name", () => {
    const card = Make.playerCard({
      player_id: "1",
      club: "ARS",
      ruled_out: true,
      notes: { a: "b" },
      tones: { a: "good" },
      lineup: "bench",
      folded: ["x"],
      folded_over: "Last 30 days",
      pickup: "keeper",
      standing: { PTS: 1 },
      helps: ["PTS"],
      as_of: "2026-01-01T00:00:00Z",
    })
    assert.deepStrictEqual(
      [card.ruled_out, card.notes, card.tones, card.lineup, card.folded, card.folded_over, card.pickup, card.standing, card.helps, card.as_of],
      [true, { a: "b" }, { a: "good" }, "bench", ["x"], "Last 30 days", "keeper", { PTS: 1 }, ["PTS"], "2026-01-01T00:00:00Z"],
    )
    const stat = Make.stat({ label: "a", value: "b", tone: "good", url: "u", better: "higher", hint: "h" })
    assert.deepStrictEqual([stat.tone, stat.url, stat.better, stat.hint], ["good", "u", "higher", "h"])
    const group = Make.statGroup({ title: "t", stats: [stat], note: "n", tab: "x" })
    assert.deepStrictEqual([group.stats.length, group.note, group.tab], [1, "n", "x"])
    const back = Make.expectedReturn({ firm: true, source: "FPL", day: "2026-11-28", status: "injured", word: "w", as_of: "2026-11-20", url: "u" })
    assert.deepStrictEqual([back.day, back.status, back.word, back.as_of, back.url], ["2026-11-28", "injured", "w", "2026-11-20", "u"])
    const mate = Make.roleTeammate({ name: "A", player_id: "1", position: "MID", status: "O", expected_return: back })
    assert.deepStrictEqual([mate.player_id, mate.position, mate.status, mate.expected_return], ["1", "MID", "O", back])
    const league = Make.leagueRef({ league_id: "1", name: "L", detail: "d", url: "u", public: true })
    assert.deepStrictEqual([league.detail, league.url, league.public], ["d", "u", true])
    const fresh = Make.freshness({ session: "ok", as_of: "a", synced_at: "s", stale: 1, stale_reads: [], sync_due: true, renews: true, syncs: true })
    assert.deepStrictEqual([fresh.as_of, fresh.synced_at, fresh.stale, fresh.sync_due, fresh.renews, fresh.syncs], ["a", "s", 1, true, true, true])
    const page = Make.playerPage({ players: [], total: 0, offset: 0, limit: 1, positions: ["MID"], views: ["v"], hints: { a: "b" }, budget: [], watchable: true, picks: [], punted: ["FG%"] })
    assert.deepStrictEqual([page.positions, page.views, page.hints, page.watchable, page.punted], [["MID"], ["v"], { a: "b" }, true, ["FG%"]])
  })
})
