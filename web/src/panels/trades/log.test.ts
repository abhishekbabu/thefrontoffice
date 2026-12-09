import { HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, expect, it } from "@effect/vitest";
import { Effect } from "effect";
import { HttpResponse } from "msw";
import type { Answer, LeagueApi } from "@/lib/queries/cache";
import type { League } from "@/lib/types";
import { TradeLogCard, net } from "@/panels/trades/log";
import { competitionOf } from "@/test/leagues";
import { page } from "@/test/play";
import { http, server } from "@/test/server";

type TradeLog = Answer<LeagueApi["tradeLog"]>;

type LoggedTrade = TradeLog["trades"][number];

const competition = competitionOf({ key: "nfl-sleeper", logs_trades: true });
const league: League = { league_id: "L1", name: "Sunday Money", detail: "", url: "", public: false };

const trade = (over: Partial<LoggedTrade> = {}): LoggedTrade => ({
  when: "2026-11-20T18:00:00Z",
  team_id: "2",
  team: "Rival",
  gave: { players: ["Reaves"], player_ids: ["r"], scored: 40, games: 3 },
  got: { players: ["McDaniels"], player_ids: ["m"], scored: 52.5, games: 3 },
  verdict: null,
  ...over,
});

describe("a trade made", () => {
  it("nets what you got against what you gave", () => {
    expect(net(trade())).toBe(12.5);
  });

  it("has no net until either side has played, and counts an unplayed side as nothing once the other has", () => {
    const unplayed = { scored: null, games: 0 };
    const fresh = trade({ gave: { ...trade().gave, ...unplayed }, got: { ...trade().got, ...unplayed } });

    expect(net(fresh)).toBeNull();
    expect(net(trade({ gave: { ...trade().gave, ...unplayed } }))).toBe(52.5);
  });
});

describe("Trades made", () => {
  it.layer(page("/nfl-sleeper/L1/trades"), { buildPerTest: true })("the card", (it) => {
    it.effect("lists each trade with both sides since and the call it had as an offer", () =>
      Effect.gen(function* () {
        const called = trade({
          verdict: {
            team_id: "2",
            giving_ids: ["r"],
            receiving_ids: ["m"],
            call: "decline",
            playoffs_change: -0.03,
            total: -0.7,
            measure: "points",
            at: "2026-11-19T18:00:00Z",
          },
        });

        server.use(
          http.get("*/trades/made", () =>
            HttpResponse.json({ trades: [called, trade({ team: "Other", when: "2026-10-01T18:00:00Z" })], measure: "points" } satisfies TradeLog),
          ),
        );

        const play = yield* HtmlPlay.make(TradeLogCard, { competition, league });

        yield* play.expect(Locator.text("Rival")).toExist();

        const text = play.root.text();

        assert.include(text, "Decline");

        assert.include(text, "+12.5");

        assert.include(text, "52.5 in 3 g");

        assert.include(text, "—");
      }),
    );

    it.effect("says when no trade was made", () =>
      Effect.gen(function* () {
        server.use(http.get("*/trades/made", () => HttpResponse.json({ trades: [], measure: "points" })));

        const play = yield* HtmlPlay.make(TradeLogCard, { competition, league });

        yield* play.expect(Locator.text("No trades made.")).toExist();
      }),
    );

    it.effect("reads a trade neither side has played since as no games yet, not a zero", () =>
      Effect.gen(function* () {
        const unplayed = { scored: null, games: 0 };
        const fresh = trade({ gave: { ...trade().gave, ...unplayed }, got: { ...trade().got, ...unplayed } });

        server.use(http.get("*/trades/made", () => HttpResponse.json({ trades: [fresh], measure: "points" } satisfies TradeLog)));

        const play = yield* HtmlPlay.make(TradeLogCard, { competition, league });

        yield* play.expect(Locator.text("Rival")).toExist();

        const text = play.root.text();

        assert.include(text, "no games yet");

        assert.notInclude(text, "0.0");
      }),
    );
  });
});
