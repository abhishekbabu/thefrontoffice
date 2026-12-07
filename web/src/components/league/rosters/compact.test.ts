import { describe, expect, it } from "vitest";
import { actOn, backBy, folds, grouped, shownColumns } from "@/components/league/rosters/compact";
import type { PlayerCard } from "@/lib/types";

const card = (id: string, more: Partial<PlayerCard> = {}): PlayerCard => ({
  player_id: id,
  club: "",
  helps: [],
  range: null,
  standing: {},
  this_week: null,
  columns: { Player: id, Value: "9.0", PTS: "20.0" },
  values: {},
  pickup: null,
  claim: null,
  ruled_out: false,
  lineup: null,
  folded: [],
  folded_over: "",
  expected_return: null,
  dependence: null,
  dependences: [],
  market: null,
  as_of: null,
  notes: {},
  tones: {},
  roles: { Player: "player" },
  ...more,
});

const market = (call: "sell_high" | "hold" | "buy_low", strong: boolean) => ({
  call,
  recent: 9.3,
  season: 13.2,
  prior: null,
  inflated: false,
  measure: "value",
  trend: "down" as const,
  strong,
  trading: true,
  label: "",
  reasons: "",
});

describe("a compact roster", () => {
  it("tucks away folded columns until asked, and offers the toggle only where a row folds any", () => {
    const rows = [card("a", { folded: ["PTS"], folded_over: "Last 30 days, a game" })];

    expect(Object.keys(shownColumns(rows, false)[0]!.columns)).toEqual(["Player", "Value"]);
    expect(Object.keys(shownColumns(rows, true)[0]!.columns)).toContain("PTS");
    expect(folds(rows)).toEqual({ PTS: "Last 30 days, a game" });
    expect(folds([card("b")])).toEqual({});
  });

  it("keeps a points row's games left in view with its counts folded", () => {
    const row = card("a", {
      columns: { Player: "a", FPTS: "30.4", PTS: "17.7", "G left": "3" },
      roles: { Player: "player", "G left": "games" },
      folded: ["PTS"],
    });

    expect(Object.keys(shownColumns([row], false)[0]!.columns)).toEqual(["Player", "FPTS", "G left"]);
  });

  it("puts the ruled out and the reserve slots out, the bench on the bench, and the rest starting", () => {
    const groups = grouped([
      card("start", { lineup: "starter" }),
      card("bench", { lineup: "bench" }),
      card("il", { lineup: "reserve" }),
      card("hurt", { lineup: "starter", ruled_out: true }),
      card("unsaid"),
    ]);

    expect(groups.starting.map((r) => r.player_id)).toEqual(["start", "unsaid"]);
    expect(groups.bench.map((r) => r.player_id)).toEqual(["bench"]);
    expect(groups.out.map((r) => r.player_id)).toEqual(["il", "hurt"]);
  });

  it("lists drops first, then strong calls, and never a lean or a hold", () => {
    const acts = actOn(
      [
        card("lean", { market: market("sell_high", false) }),
        card("sell", { market: market("sell_high", true) }),
        card("held", { market: market("hold", true) }),
        card("drop"),
      ],
      new Set(["drop"]),
    );

    expect(acts.map((a) => [a.id, a.act])).toEqual([
      ["drop", "drop"],
      ["sell", "sell_high"],
    ]);

    expect(acts[1]!.why).toContain("9.3");
  });

  it("says a strong call in the server's words, which are his form while trades are closed", () => {
    const peaking = { ...market("sell_high", true), trading: false, label: "Peaking" };

    const [act] = actOn([card("hot", { market: peaking })], new Set());

    expect(act!.label).toBe(peaking.label);
  });

  it("dates a return only where the source does", () => {
    const back = { day: "2027-01-02", firm: true, source: "ESPN", status: "Out", word: "", as_of: null, url: "" };

    expect(backBy(card("a", { expected_return: back }))).toContain("2 Jan");
    expect(backBy(card("b"))).toBe("");
  });
});
