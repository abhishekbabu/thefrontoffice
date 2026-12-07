import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { expect } from "vitest";
import { figure, keyMoves, Moves, moveText } from "@/components/league/players/trend-rows";
import { page, showing } from "@/test/play";
import { share, trendOf } from "@/test/trends";

describe("a trend's figures", () => {
  it("read a percentage in whole points, a small rate to two places and a count whole", () => {
    expect(figure(0.712, true)).toBe("71");
    expect(figure(0.31, false)).toBe(".31");
    expect(figure(4.25, false)).toBe("4.3");
    expect(figure(31.4, false)).toBe("31");
  });

  it("say the season figure, then the recent one", () => {
    expect(moveText(share("xGI/90", 0.31, 0.52, "up"))).toBe("xGI/90 .31→.52");
  });

  it("show the two shares that moved most, the biggest first, so a phone's one is the one that moved", () => {
    const trend = trendOf("p", {
      measures: [share("Snap %", 0.5, 0.52, "flat", true), share("Touches", 4, 3, "down"), share("Tgt %", 0.1, 0.2, "up", true)],
    });

    expect(keyMoves(trend).map((m) => m.label)).toEqual(["Tgt %", "Touches"]);

    expect(keyMoves(trendOf("q", { measures: [share("Min", 30, 30, "flat"), share("xGI/90", 0.3, 0.6, "up")] })).map((m) => m.label)).toEqual([
      "xGI/90",
      "Min",
    ]);
  });
});

describe("Moves", () => {
  it.layer(page(), { buildPerTest: true })("a row's moves", (it) => {
    it.effect("mark each way with an arrow and say it in full", () =>
      Effect.gen(function* () {
        const trend = trendOf("p", { measures: [share("Min", 21, 31, "up"), share("Usg", 19, 15, "down")] });

        const play = yield* HtmlPlay.make(showing((h) => Moves(h, trend)), {});

        yield* play.expect(HtmlLocator.label("Min up, 21 to 31")).toExist();

        yield* play.expect(HtmlLocator.label("Usg down, 19 to 15")).toExist();

        assert.include(play.root.text(), "Min 21→31↑");
      }),
    );
  });
});
