import { describe, expect, it } from "@effect/vitest";
import { dropOf, helpsOf, picksOf } from "@/components/league/players/picks";
import { actionOf } from "@/test/actions";
import { cardOf } from "@/test/players";

const players = ["a", "b", "c", "d", "e", "f"].map((id) => cardOf(id));
const add = (id: string) => actionOf({ key: `add:${id}`, player_id: id, pickup: "streamer" });

describe("the picks for your needs", () => {
  it("tops the to-do list's add up to three from the ranking after it", () => {
    const picks = picksOf({ players, picks: [add("a")] });

    expect(picks.map((p) => p.card.player_id)).toEqual(["a", "b", "c"]);

    expect(picks.map((p) => p.move?.player_id)).toEqual(["a", undefined, undefined]);
  });

  it("shows every add the to-do list names, up to five", () => {
    expect(picksOf({ players, picks: players.map((p) => add(p.player_id)) })).toHaveLength(5);
  });

  it("names the drop and what the add swings, else the needs he helps", () => {
    const out = { side: "out" as const, player_id: "z", name: "Rudy Gobert", position: "C", team: "MIN", held: "starter" as const, figures: [], as_of: null };
    const move = { ...add("a"), swings: ["AST"], players: [out] };

    expect(dropOf(move)).toBe("Rudy Gobert");

    expect(dropOf(undefined)).toBeUndefined();

    expect(helpsOf({ card: cardOf("a", { helps: ["FG%"] }), move })).toEqual(["AST"]);

    expect(helpsOf({ card: cardOf("b", { helps: ["FG%"] }), move: undefined })).toEqual(["FG%"]);
  });
});
