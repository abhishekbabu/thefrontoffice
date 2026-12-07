import { describe, expect, it } from "vitest";
import type { ActivityRow } from "@/lib/types";
import { sections } from "@/components/league/move";

describe("sections", () => {
  it("reads one manager's move as what he added and what he let go", () => {
    const claim: ActivityRow = {
      when: "11 Nov",
      who: "Me",
      what: "Waiver",
      detail: "",
      is_mine: true,
      is_opponent: false,
      bid: "$14",
      bid_value: null,
      at: null,
      moves: [
        { player_id: "wr9", player: "Waiver WR", position: "WR", team: "NYJ", change: "added", manager: "Me", team_id: "" },
        { player_id: "rb1", player: "Good RB", position: "RB", team: "BUF", change: "dropped", manager: "Me", team_id: "" },
      ],
    };

    expect(sections(claim).map((s) => [s.title, s.moves.map((m) => m.player)])).toEqual([
      ["Added", ["Waiver WR"]],
      ["Dropped", ["Good RB"]],
    ]);
  });
});
