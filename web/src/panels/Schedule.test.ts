import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import type { ScheduleRow } from "@/lib/types";
import { Season } from "@/panels/Schedule";
import { page, showing } from "@/test/play";

const row = (label: string, extra: Partial<ScheduleRow> = {}): ScheduleRow => ({
  label,
  week: 0,
  win: null,
  date: "",
  opponent: "rival",
  detail: "",
  result: "",
  outcome: null,
  is_current: false,
  marks: [],
  playoffs: false,
  categories: {},
  ...extra,
});

const season = (rows: ScheduleRow[]) => HtmlPlay.make(showing((h) => Season(h, { rows })), {});

describe("Season", () => {
  it.layer(page(), { buildPerTest: true })("a row", (it) => {
    it.effect("names what else falls in a week beside it, in words", () =>
      Effect.gen(function* () {
        const play = yield* season([
          row("Week 10", { is_current: true, result: "119.24-103.90" }),
          row("Week 11", { marks: ["Trade deadline"] }),
        ]);

        assert.match(play.root.text(), /Week 10.*live 119\.24-103\.90.*Week 11.*Trade deadline/);
      }),
    );

    it.effect("puts the opponent's record now beside their name for a week still to be decided", () =>
      Effect.gen(function* () {
        const play = yield* season([row("Week 12", { opponent: "Rival", detail: "4-6" })]);

        assert.include(play.root.text(), "Rival4-6");

        yield* play.expect(HtmlLocator.role("button", { name: "Record now 4-6" })).toExist();
      }),
    );

    it.effect("shrinks a week already played to a chip, its score and opponent in its name, and no record now", () =>
      Effect.gen(function* () {
        const played = row("Week 3", { opponent: "Rival", detail: "5-5", result: "140.19-132.14", outcome: "won" });
        const lost = row("Week 4", { opponent: "Other", result: "90-100", outcome: "lost" });

        const play = yield* season([played, lost, row("Week 5")]);

        assert.notInclude(play.root.text(), "5-5");

        yield* play.expect(HtmlLocator.role("button", { name: "Week 3 W 140.19-132.14 vs Rival" })).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: "Week 4 L 90-100 vs Other" })).toExist();

        // The played weeks' record heads them; the week to come keeps its row.
        assert.match(play.root.text(), /Played1-1.*Ahead1 weeks.*Week 5/);
      }),
    );

    it.effect("says your chance of winning a week to come, where the season is simulated", () =>
      Effect.gen(function* () {
        const play = yield* season([row("Week 8", { win: 0.734 }), row("Week 9")]);

        assert.include(play.root.text(), "73% to win");

        assert.lengthOf(play.root.text().match(/to win/g) ?? [], 1);
      }),
    );

    it.effect("keeps a playoff round beside the opponent once the week is decided", () =>
      Effect.gen(function* () {
        const final = row("Week 17", { opponent: "Rival", detail: "Final", playoffs: true, result: "1-2", outcome: "lost" });

        const play = yield* season([final]);

        assert.include(play.root.text(), "RivalFinalL 1-2");
      }),
    );
  });
});
