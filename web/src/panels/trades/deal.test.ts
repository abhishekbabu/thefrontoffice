import { describe, expect, it } from "@effect/vitest";
import type { PlayerCard } from "@/lib/types";
import { named, returnSaid } from "@/panels/trades/deal";

const card = (over: Partial<PlayerCard> = {}): PlayerCard => ({
  player_id: "k",
  club: "",
  helps: [],
  range: null,
  standing: {},
  this_week: null,
  columns: { Player: "Kawhi Leonard" },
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
  ...over,
});

const back = (day: string | null, firm: boolean) => ({
  day,
  firm,
  source: "ESPN",
  status: "Out",
  word: "",
  as_of: null,
  url: "",
});

describe("a player in the deal", () => {
  it("goes by the column the server marks as his name", () => {
    expect(named(card())).toBe("Kawhi Leonard");
  });

  it("says when he is due back, and whether the source stands by it", () => {
    expect(returnSaid(card({ expected_return: back("2026-12-12", true) }))).toBe("back ~12 Dec");

    expect(returnSaid(card({ expected_return: back("2026-12-12", false) }))).toContain("unsure");

    expect(returnSaid(card({ expected_return: back(null, false) }))).toContain("no date");
  });

  it("says nothing of one who is not hurt", () => {
    expect(returnSaid(card())).toBe("");
  });
});
