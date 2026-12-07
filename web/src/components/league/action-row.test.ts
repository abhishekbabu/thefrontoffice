import { HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, it } from "@effect/vitest";
import { Effect } from "effect";
import { Compared, Row } from "@/components/league/action-row";
import { printedOn } from "@/components/ui/as-of";
import type { MovePlayer } from "@/lib/types";
import { page, showing } from "@/test/play";

const valued = (name: string): MovePlayer => ({
  side: "in",
  player_id: name,
  name,
  position: "PG",
  team: "BOS",
  held: "free agent",
  figures: [
    { label: "Cat value/g", value: "1.2", tone: "neutral", url: "", better: null, hint: "A game's worth across the categories." },
    { label: "Weak in", value: "FG% .380", tone: "neutral", url: "", better: null, hint: "" },
  ],
  as_of: null,
});

it.layer(page(), { buildPerTest: true })("a row's ranges", (it) => {
  it.effect("sets the start's range and the sat player's beside the reason", () =>
    Effect.gen(function* () {
      const ranges = { start: { floor: 6, median: 10.9, ceiling: 19, games: 1, unit: "" }, sit: { floor: 7, median: 11.4, ceiling: 13, games: 1, unit: "" }, stance: "chase" as const, category: "" };

      const play = yield* HtmlPlay.make(
        showing((h) =>
          h.ol(Row(h, { key: "odds", badge: { label: "Soon", variant: "info" }, title: "Start X over Y", reason: "Behind: start X for the higher ceiling", when: "", ranges })),
        ),
        {},
      );

      assert.lengthOf(play.root.all(Locator.attr("data-median", "")), 2);

      assert.include(play.root.text(), "Behind: start X for the higher ceiling");
    }),
  );
});

it.layer(page(), { buildPerTest: true })("players compared", (it) => {
  it.effect("lets a figure that is the app's own measure explain itself, and leaves the league's plain", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(
        showing((h) => Compared(h, { key: "swap", players: [valued("A"), valued("B")] })),
        {},
      );

      const explained = play.root.all(Locator.attr("aria-label")).map((node) => node.attrs?.["aria-label"]);

      assert.deepStrictEqual(explained, ["Cat value/g: A game's worth across the categories."]);

      assert.include(play.root.text(), "Weak inFG% .380FG% .380");
    }),
  );

  it.effect("dates a player whose figures come from a stale copy, and only him", () =>
    Effect.gen(function* () {
      const stale = { ...valued("Stale"), as_of: "2026-11-22T18:00:00Z" };

      const play = yield* HtmlPlay.make(showing((h) => Compared(h, { key: "swap", players: [stale, valued("Fresh")] })), {});

      const heads = play.root.all(Locator.tag("th")).map((node) => Locator.textOf(node));

      assert.include(heads.find((text) => text.includes("Stale")), `as of ${printedOn(stale.as_of)}`);

      assert.notInclude(heads.find((text) => text.includes("Fresh")), "as of");
    }),
  );
});

it.layer(page(), { buildPerTest: true })("a claim on waivers", (it) => {
  it.effect("says when it clears and the games of his it misses", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(
        showing((h) =>
          h.ol(
            Row(h, {
              key: "add",
              badge: { label: "Soon", variant: "warn" },
              title: "Claim X, drop Y",
              reason: "",
              when: "",
              claim: {
                player_id: "x",
                clears: "2026-11-25",
                missed: 1,
                plays_before: true,
                label: "Clears Wed 25 Nov · misses 1 game",
                tone: "warning",
              },
            }),
          ),
        ),
        {},
      );

      assert.include(play.root.text(), "Clears Wed 25 Nov · misses 1 game");
    }),
  );
});
