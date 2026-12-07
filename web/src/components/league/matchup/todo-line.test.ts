import type { Html } from "@effect/ui/html";
import { HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { Compared } from "@/components/league/action-row";
import { TodoLine, gained, summed } from "@/components/league/matchup/todo-line";
import type { MovePlayer } from "@/lib/types";
import { page, showing } from "@/test/play";

const figure = (label: string, value: string) => ({ label, value, tone: "neutral" as const, url: "", better: null, hint: "" });

const player = (name: string, status: string): MovePlayer => ({
  side: "in",
  player_id: name,
  name,
  position: "PG",
  team: "BOS",
  held: "free agent",
  figures: [figure("Min/g", "24.0"), figure("Status", status)],
  as_of: null,
});

describe("what a move adds", () => {
  it("is signed, with its unit and what it is counted over", () => {
    assert.strictEqual(gained({ value: 17.4, unit: "pts", over: "GW15-18" }), "+17.4 pts · GW15-18");

    assert.strictEqual(gained({ value: 7.4, unit: "fpts", over: "" }), "+7.4 fpts");
  });

  it("sums only where every counted move shares a unit", () => {
    assert.strictEqual(summed([{ value: 4.1, unit: "pts", over: "" }, null, { value: 2.7, unit: "pts", over: "GW15-18" }]), "+6.8 pts");

    assert.isNull(summed([{ value: 4.1, unit: "pts", over: "" }, { value: 1, unit: "value", over: "" }]));

    assert.isNull(summed([null]));
  });
});

it.layer(page(), { buildPerTest: true })("a to-do line", (it) => {
  it.effect("says the move, what it is for and what it adds on the line, the players behind it", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(
        showing((h) =>
          h.ol(
            TodoLine(h, {
              key: "add",
              badge: { label: "Soon", variant: "info" },
              title: "Shead for Gobert",
              reason: "Streamer.",
              pickup: "streamer",
              gain: { value: 7.4, unit: "fpts", over: "" },
              players: [player("Shead", "fit"), player("Gobert", "fit")],
            }),
          ),
        ),
        {},
      );

      const line = Locator.textOf(play.root.all(Locator.tag("summary"))[0]!);

      assert.include(line, "Shead for Gobert");

      assert.include(line, "Streamer");

      assert.include(line, "+7.4 fpts");

      assert.include(line, "compare");

      assert.lengthOf(play.root.all(Locator.tag("table")), 1);
    }),
  );

  it.effect("tags a start the odds turned with the end of his range it is for, both ranges inside", () =>
    Effect.gen(function* () {
      const ranges = (stance: "chase" | null) => ({
        start: { floor: 6, median: 10.9, ceiling: 19, games: 1, unit: "" },
        sit: { floor: 7, median: 11.4, ceiling: 13, games: 1, unit: "" },
        stance,
        category: stance ? "3PTM" : "",
      });

      const line = <M>(h: Html.H<M>, key: string, stance: "chase" | null) =>
        TodoLine(h, { key, badge: { label: "Soon", variant: "info" }, title: `Start X over Y ${key}`, reason: "", ranges: ranges(stance) });

      const play = yield* HtmlPlay.make(
        showing((h) => h.ol(line(h, "turned", "chase"), line(h, "plain", null))),
        {},
      );

      const [turned, plain] = play.root.all(Locator.tag("summary")).map((summary) => Locator.textOf(summary));

      assert.include(turned, "3PTM ceiling");

      assert.notInclude(plain, "ceiling");

      assert.lengthOf(play.root.all(Locator.attr("data-median", "")), 4);
    }),
  );

  it.effect("compares only the figures somebody has", () =>
    Effect.gen(function* () {
      const play = yield* HtmlPlay.make(
        showing((h) => Compared(h, { key: "swap", players: [player("A", "—"), player("B", "—")] })),
        {},
      );

      const labels = play.root.all(Locator.tag("tr")).map((row) => Locator.textOf(row));

      assert.isTrue(labels.some((text) => text.startsWith("Min/g")));

      assert.isFalse(labels.some((text) => text.startsWith("Status")));
    }),
  );
});
