import { HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, expect, it } from "@effect/vitest";
import { Effect } from "effect";
import { NeedsPicks, dropOf, helpsOf, picksOf, weekOf } from "@/components/league/players/picks";
import { actionOf } from "@/test/actions";
import { page, showing } from "@/test/play";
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

describe("a pick's week", () => {
  it("reads the competition's own week where it sends one, toned", () => {
    const week = { label: "Bye", value: "0.0 proj", tone: "warning" as const, url: "", better: null, hint: "" };

    expect(weekOf(cardOf("a", { this_week: week }))).toEqual([{ text: "Bye · 0.0 proj", tone: "warning" }]);
  });

  it("else reads his games left and value off the columns that hold them", () => {
    const card = cardOf("a", {
      columns: { Player: "a", "G left": "3", Value: "10.9" },
      roles: { Player: "player", "G left": "games", Value: "value" },
    });

    expect(weekOf(card).map((w) => w.text)).toEqual(["3 g", "val 10.9"]);

    expect(weekOf(cardOf("b"))).toEqual([]);
  });
});

it.layer(page(), { buildPerTest: true })("a pick's row", (it) => {
  it.effect("marks the range of a pick the week was simulated for, and none for the rest", () =>
    Effect.gen(function* () {
      const ranged = cardOf("a", { range: { floor: 6, median: 10.9, ceiling: 19, games: 1, unit: "" } });
      const picks = [{ card: ranged, move: undefined }, { card: cardOf("b"), move: undefined }];

      // SAFETY: nothing here clicks a row, so the message a click would send is never made.
      const unopened = () => undefined as never;

      const play = yield* HtmlPlay.make(showing((h) => h.div(NeedsPicks(h, { picks, short: [], onOpen: unopened }))), {});

      assert.lengthOf(play.root.all(Locator.attr("data-median", "")), 1);
    }),
  );
});
