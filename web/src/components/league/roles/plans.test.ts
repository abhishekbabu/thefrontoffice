import { describe, expect, it } from "vitest";
import { moveWords } from "@/components/league/roles/plan-form";
import { draftOf, title } from "@/components/league/roles/plans";

const move = { move_id: "a", day: "2026-12-12", drop_id: "", drop_name: "", add_id: "", add_name: "", returning: "", void: "", done: null };

describe("a planned move", () => {
  it("reads as an instruction, the add first", () => {
    expect(title({ ...move, drop_id: "r", drop_name: "Austin Reaves" })).toBe("Drop Austin Reaves");

    expect(title({ ...move, drop_id: "r", drop_name: "Austin Reaves", add_id: "p", add_name: "Paul Reed" })).toBe(
      "Add Paul Reed, drop Austin Reaves",
    );
  });

  it("names a player by id where it has no name for him", () => {
    expect(title({ ...move, drop_id: "4881" })).toBe("Drop 4881");
  });
});

describe("planning a move", () => {
  it("words it as the competition's own move: an add and a drop, or a transfer in and out", () => {
    expect([moveWords("waiver"), moveWords("transfer")]).toEqual([
      { add: "Add", drop: "Drop" },
      { add: "Transfer in", drop: "Transfer out" },
    ]);
  });

  it("starts a change from the move as planned, without its id or whether it is void", () => {
    expect(draftOf({ ...move, drop_id: "r", drop_name: "Austin Reaves", void: "gone" })).toEqual({
      day: "2026-12-12",
      drop_id: "r",
      drop_name: "Austin Reaves",
      add_id: "",
      add_name: "",
      returning: "",
    });
  });
});
