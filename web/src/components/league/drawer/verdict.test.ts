import { assert, describe, it } from "@effect/vitest";
import { unsaid, verdictReason } from "@/components/league/drawer/verdict";
import type { PlayerDetail } from "@/lib/types";
import { role } from "@/test/players";

type Market = NonNullable<PlayerDetail["market"]>;

const MARKET: Market = {
  call: "sell_high",
  recent: 9.3,
  season: 13.2,
  prior: null,
  inflated: true,
  measure: "value",
  trend: "down",
  strong: true,
  trading: true,
  label: "Sell high",
  reasons: "",
};

describe("why the call on a player is what it is", () => {
  it("names whose absence his role is borrowed from and when they are back, then his season against lately", () => {
    const reason = verdictReason({ market: MARKET, dependences: [role("boosted")] });

    assert.include(reason, "Bowers is out");

    assert.include(reason, "12 Dec");

    assert.include(reason, "13.2 value a game this season → 9.3 lately");
  });

  it("says a borrowed role ends even where no teammate is read, and adds last season where it was", () => {
    const reason = verdictReason({ market: { ...MARKET, prior: 11 }, dependences: [] });

    assert.include(reason, "role ends when a teammate returns");

    assert.include(reason, "11.0 last season");
  });

  it("gives only the figures where his role is his own, and nothing without a call", () => {
    assert.notInclude(verdictReason({ market: { ...MARKET, inflated: false }, dependences: [] }), "role");

    assert.strictEqual(verdictReason({ market: null, dependences: [] }), "");
  });
});

describe("the roles his header chips", () => {
  it("leaves out the boost the verdict's sentence names, and keeps the rest", () => {
    const boosted = role("boosted");
    const behind = role("behind");

    assert.deepStrictEqual(unsaid({ market: MARKET, dependences: [boosted, behind] }), [behind]);

    assert.deepStrictEqual(unsaid({ market: { ...MARKET, inflated: false }, dependences: [boosted, behind] }), [boosted, behind]);

    assert.deepStrictEqual(unsaid({ market: null, dependences: [boosted] }), [boosted]);
  });
});
