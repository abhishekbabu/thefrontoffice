import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { assert, it } from "@effect/vitest";
import { Effect } from "effect";
import { BuildApplied } from "@/components/league/builds/applied";
import { page, showing } from "@/test/play";

const applied = (punted: string[], change?: string) =>
  HtmlPlay.make(
    showing((h) => h.div.children(BuildApplied(h, { punted, change }))),
    {},
  );

it.layer(page(), { buildPerTest: true })("the build a ranking was made under", (it) => {
  it.effect("names the build, with the way to change it", () =>
    Effect.gen(function* () {
      const play = yield* applied(["FG%", "AST"], "/nba-yahoo/L1/season");

      assert.include(play.root.text(), "Ranked under punt FG% + AST");

      yield* play.expect(HtmlLocator.role("link", { name: "change" })).toHaveAttribute("href", "/nba-yahoo/L1/season");
    }),
  );

  it.effect("says nothing where no category is punted", () =>
    Effect.gen(function* () {
      const play = yield* applied([]);

      assert.strictEqual(play.root.text(), "");
    }),
  );
});
