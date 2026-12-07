import { Html } from "@effect/ui/html";
import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, it } from "@effect/vitest";
import { Effect, Schema } from "effect";
import { Scoreboard, type Contest, type ContestLine, type ScoreDay } from "@/components/league/matchup/scoreboard";
import type { CategoryLine } from "@/lib/types";
import { page, showing } from "@/test/play";

const margin = { low: -12.5, median: 4.2, high: 20 };

function line(name: string, win: number, standing: ContestLine["standing"], locked = false): ContestLine {
  return { name, mine: "43", theirs: "39", projected_mine: "50", projected_theirs: "48", win, standing, locked };
}

const CATEGORIES: Contest = {
  format: "categories",
  win: 0.12,
  margin,
  lines: [line("BLK", 0.73, "close"), line("PTS", 0.99, "safe", true), line("FG%", 0.0, "lost"), line("REB", 0.12, "lost")],
  moves: [{ key: "a", title: "Shead for Gobert", flips: ["BLK"], costs: ["AST"], win_change: null, day: null }],
  games_mine: 35,
  games_theirs: 33,
};

function board(contest: Contest, { day, table }: { day?: ScoreDay; table?: CategoryLine[] } = {}) {
  return HtmlPlay.make(showing((h) => Scoreboard(h, { contest, day, table })), {});
}

it.layer(page(), { buildPerTest: true })("Scoreboard", (it) => {
  it.effect("says each category's standing in words, with the move that flips a close one under it", () =>
    Effect.gen(function* () {
      const play = yield* board(CATEGORIES);

      const text = play.root.text();

      assert.include(text, "chase 1 · safe 1 · lost 2");

      assert.match(text, /BLK43–39◐ close 73%↳ Shead for Gobert flips BLK · costs AST/);

      assert.include(text, "● locked 99%");

      // The strip above says the games left; the card does not say them again.
      assert.notInclude(text, "Games left");
    }),
  );

  it.effect("puts a move that flips two close categories under the first, once", () =>
    Effect.gen(function* () {
      const play = yield* board({
        ...CATEGORIES,
        lines: [line("3PTM", 0.16, "close"), line("AST", 0.43, "close"), line("PTS", 0.99, "safe")],
        moves: [{ key: "a", title: "Shead for Gobert", flips: ["3PTM", "AST"], costs: [], win_change: null, day: null }],
      });

      const text = play.root.text();

      assert.strictEqual(text.split("↳").length - 1, 1);

      assert.match(text, /3PTM43–39◐ close 16%↳ Shead for Gobert flips 3PTM, AST/);
    }),
  );

  it.effect("opens a flipping move from its line, and adds nothing under a close category no move flips", () =>
    Effect.gen(function* () {
      const opening = Html.component({ name: "Opening", model: Schema.Array(Schema.String), message: Schema.String }).make({
        init: () => [],
        update: ($, key) => [...$.model, key],
        view: (h, opened) =>
          h.div(
            Scoreboard(h, {
              contest: { ...CATEGORIES, lines: [...CATEGORIES.lines, line("AST", 0.4, "close")] },
              onMove: (key) => key,
            }),
            h.output(opened.join(",")),
          ),
      });

      const play = yield* HtmlPlay.make(opening, {});

      assert.notMatch(play.root.text(), /AST.*↳/);

      yield* play.click(HtmlLocator.role("button", { name: /Shead for Gobert flips BLK/ }));

      assert.deepStrictEqual(play.root.all(Locator.tag("output")).map((node) => Locator.textOf(node)), ["a"]);
    }),
  );

  it.effect("folds the lost categories to one line", () =>
    Effect.gen(function* () {
      const play = yield* board(CATEGORIES);

      const summaries = play.root.all(Locator.tag("summary")).map((node) => Locator.textOf(node));

      assert.deepStrictEqual(summaries, ["○ FG% · REB lost"]);
    }),
  );

  it.effect("keeps the full table behind a line, the day's where one is stepped to", () =>
    Effect.gen(function* () {
      const table: CategoryLine[] = [{ name: "BLK", mine: "4", theirs: "2", lead: "mine", win: 0.73 }];

      const day: ScoreDay = { day: "2026-12-06", title: "Sun 6 Dec", lines: table, contest: null };

      const play = yield* board(CATEGORIES, { day, table });

      const summaries = play.root.all(Locator.tag("summary")).map((node) => Locator.textOf(node));

      assert.include(summaries, "All categories · Sun 6 Dec");

      assert.match(play.root.text(), /BLK4–2/);
    }),
  );

  it.effect("reads a points week as one margin and the moves that raise the chance", () =>
    Effect.gen(function* () {
      const play = yield* board({
        format: "points",
        win: 0.55,
        margin,
        lines: [],
        moves: [{ key: "s", title: "Start X over Y", flips: [], costs: [], win_change: 0.028, day: null }],
        games_mine: null,
        games_theirs: null,
      });

      const text = play.root.text();

      assert.include(text, "55% to win");

      assert.match(text, /Margin\+4\.2−12\.5 to \+20\.0/);

      assert.include(text, "↳ Start X over Y");

      // A points week has no categories to flip or cost: its moves say only what they do to the chance.
      assert.notMatch(text, /flips|costs/);
    }),
  );
});
