import { HtmlPlay } from "@effect/ui/html/testing";
import { assert, it } from "@effect/vitest";
import { Effect } from "effect";
import { Swing, type Contest, type ContestLine, type SwingDay } from "@/components/league/matchup/swing";
import { page, showing } from "@/test/play";

const margin = { low: -12.5, median: 4.2, high: 20 };

function line(name: string, win: number, standing: ContestLine["standing"], locked = false): ContestLine {
  return { name, mine: "", theirs: "", projected_mine: "50", projected_theirs: "48", win, standing, locked };
}

function text(contest: Contest, day?: SwingDay) {
  return Effect.gen(function* () {
    const play = yield* HtmlPlay.make(showing((h) => Swing(h, { contest, day })), {});

    return play.root.text();
  });
}

it.layer(page(), { buildPerTest: true })("Swing", (it) => {
  it.effect("groups categories close, safe and lost, with the moves that flip each close one", () =>
    Effect.gen(function* () {
      const shown = yield* text({
        format: "categories",
        win: 0.62,
        margin,
        lines: [line("BLK", 0.5, "close"), line("PTS", 0.99, "safe", true), line("FG%", 0.05, "lost")],
        moves: [{ key: "a", title: "Add Gobert", flips: ["BLK"], win_change: null, day: null }],
        games_mine: null,
        games_theirs: null,
      });

      assert.include(shown, "62% to win");

      assert.match(shown, /Close · 1BLK50–4850%Add Gobert/);

      assert.match(shown, /Safe · 1PTS50–4899%locked/);

      assert.match(shown, /Lost · 1FG%50–485%/);

      assert.notInclude(shown, "Margin");
    }),
  );

  it.effect("reads a points week as one margin and the moves that raise the chance", () =>
    Effect.gen(function* () {
      const shown = yield* text({
        format: "points",
        win: 0.55,
        margin,
        lines: [],
        moves: [{ key: "s", title: "Start X over Y", flips: [], win_change: 0.028, day: null }],
        games_mine: 9,
        games_theirs: 11,
      });

      assert.include(shown, "Games left9–11");

      assert.include(shown, "55% to win");

      assert.include(shown, "Margin+4.2−12.5 to +20.0");

      assert.include(shown, "Start X over Y+2.8 pts");

      assert.notInclude(shown, "Close");
    }),
  );

  it.effect("on a day shows its figures beside the week's chance and only the moves made for it", () =>
    Effect.gen(function* () {
      const shown = yield* text(
        {
          format: "categories",
          win: 0.62,
          margin,
          lines: [line("BLK", 0.5, "close"), line("PTS", 0.99, "safe")],
          moves: [
            { key: "a", title: "Start Gobert", flips: ["BLK"], win_change: null, day: "2026-02-12" },
            { key: "b", title: "Add Lopez", flips: ["BLK"], win_change: null, day: "2026-02-13" },
          ],
          games_mine: 30,
          games_theirs: 28,
        },
        {
          day: "2026-02-12",
          title: "Thu 12 Feb",
          lines: [{ name: "BLK", mine: "3", theirs: "1", lead: "mine", win: null }],
        },
      );

      assert.include(shown, "Swing · Thu 12 Feb");

      assert.match(shown, /BLK3–150%Start Gobert/);

      assert.notInclude(shown, "Add Lopez");

      assert.notInclude(shown, "Games left");

      assert.match(shown, /PTS99%/);
    }),
  );

  it.effect("on a day that carries them reads the chances the week stood at entering it", () =>
    Effect.gen(function* () {
      const week: Contest = {
        format: "categories",
        win: 0.62,
        margin,
        lines: [line("BLK", 0.5, "close")],
        moves: [{ key: "a", title: "Start Gobert", flips: ["BLK"], win_change: null, day: "2026-02-10" }],
        games_mine: null,
        games_theirs: null,
      };

      const shown = yield* text(week, {
        day: "2026-02-10",
        title: "Tue 10 Feb",
        lines: [],
        contest: { ...week, win: 0.3, lines: [line("BLK", 0.1, "lost")], moves: [] },
      });

      assert.include(shown, "30% to win");

      assert.match(shown, /Lost · 1BLK10%/);

      assert.notInclude(shown, "Close");
    }),
  );
});
