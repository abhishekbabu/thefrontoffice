import { describe, expect, it } from "@effect/vitest";
import { ADD_AS, cellOf, wireRow } from "@/components/league/players/wire-rows";
import { BID } from "@/components/league/managers/bids";
import { bidsOf } from "@/test/managers";
import { cardOf } from "@/test/players";

const row = cardOf("a", {
  columns: { Player: "a", Pos: "PG", AST: "5.2", Value: "10.9", "G left": "3" },
  roles: { Player: "player", "G left": "games", Value: "value" },
});

describe("a wire row", () => {
  it("says what an add is for right after the name, and leaves the folded columns out", () => {
    const shown = wireRow({ ...row, pickup: "keeper" }, { folded: new Set(["AST"]), marked: true });

    expect(Object.keys(shown.columns)).toEqual(["Player", ADD_AS, "Pos", "Value", "G left"]);

    expect(shown.columns[ADD_AS]).toBe("Keeper");
  });

  it("has no Add as column where no row of the page is marked", () => {
    expect(Object.keys(wireRow(row, { folded: new Set(), marked: false }).columns)).not.toContain(ADD_AS);
  });

  it("carries a claim's window on hover", () => {
    const claim = { player_id: "a", clears: "2026-12-08", missed: 1, plays_before: false, label: "Clears Tue 8 Dec", tone: "warning" } as const;

    expect(wireRow({ ...row, claim }, { folded: new Set(), marked: true }).notes[ADD_AS]).toBe("Clears Tue 8 Dec");
  });

  it("bids right after the name where the league's blind bids cover his position, what it beats on hover", () => {
    const shown = wireRow(row, { folded: new Set(), marked: true, bids: (card) => (card.columns.Pos === "PG" ? bidsOf("PG") : undefined) });

    expect(Object.keys(shown.columns).slice(0, 3)).toEqual(["Player", ADD_AS, BID]);

    expect([shown.columns[BID], shown.values[BID]]).toEqual(["$9", 9]);

    expect(shown.notes[BID]).toContain("70%");
  });

  it("has no Bid column where no bids cover him", () => {
    expect(Object.keys(wireRow(row, { folded: new Set(), marked: false }).columns)).not.toContain(BID);
  });

  it("reads a column by its role, not its heading", () => {
    expect(cellOf(row, "games")).toBe("3");

    expect(cellOf(cardOf("b"), "value")).toBeUndefined();
  });
});
