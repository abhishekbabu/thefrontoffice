import { describe, expect, it } from "vitest";
import { title } from "@/components/league/roles/plans";

const move = { move_id: "a", day: "2026-12-12", drop_id: "", drop_name: "", add_id: "", add_name: "", returning: "", void: "" };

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
