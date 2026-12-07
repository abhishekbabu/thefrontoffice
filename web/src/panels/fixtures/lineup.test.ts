import { HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import type { Slate } from "@/lib/types";
import { LineupFixtures } from "@/panels/fixtures/lineup";
import { page, showing } from "@/test/play";

type Run = Slate["lineup"][number];

const run = (player: string, games: { opponent: string; home: boolean; difficulty: number }[]): Run => ({
  player_id: player,
  player,
  detail: "MID · ARS",
  weeks: [{ week: 14, games }],
  flags: games.length ? [] : ["blank GW14"],
});

describe("LineupFixtures", () => {
  it.layer(page(), { buildPerTest: true })("your starters", (it) => {
    it.effect("names each starter's opponent, home or away, and its difficulty in figures; a blank in a word", () =>
      Effect.gen(function* () {
        const play = yield* HtmlPlay.make(
          showing((h) =>
            LineupFixtures(h, {
              runs: [
                run("Saka", []),
                run("Rice", [{ opponent: "MCI", home: false, difficulty: 5 }]),
                run("Raya", [
                  { opponent: "BUR", home: true, difficulty: 2 },
                  { opponent: "SHU", home: false, difficulty: 2 },
                ]),
              ],
            }),
          ),
          {},
        );

        const text = play.root.text();

        assert.match(text, /Saka.*blank.*Rice.*MCI \(A\) 5.*Raya.*BUR \(H\) 2.*SHU \(A\) 2/);

        assert.include(text, "3 players");
      }),
    );
  });
});
