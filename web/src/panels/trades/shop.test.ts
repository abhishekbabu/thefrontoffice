import { HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, expect, it } from "@effect/vitest";
import { Effect } from "effect";
import { HttpResponse } from "msw";
import type { Answer, LeagueApi } from "@/lib/queries/cache";
import { AppRoute } from "@/lib/route";
import type { League, PlayerCard, TeamRef } from "@/lib/types";
import { lifts, ShopCard, shopAsked, strongestSellHigh } from "@/panels/trades/shop";
import { competitionOf } from "@/test/leagues";
import { page } from "@/test/play";
import { http, server } from "@/test/server";

type Shopping = Answer<LeagueApi["shop"]>;

const competition = competitionOf({ key: "nba-yahoo", shops_players: true });
const league: League = { league_id: "L1", name: "GM 3", detail: "", url: "", public: false };

const teams: TeamRef[] = [
  { team_id: "1", name: "Me", detail: "", url: "", is_mine: true },
  { team_id: "2", name: "Lizzo", detail: "", url: "", is_mine: false },
];

const market = (call: "sell_high" | "hold" | "buy_low", recent: number, season: number) => ({
  call,
  recent,
  season,
  prior: null,
  inflated: false,
  measure: "value",
  trend: "flat" as const,
  strong: false,
  trading: true,
  label: call === "sell_high" ? "Sell high" : "Hold",
  reasons: `${recent} value lately · ${season} season`,
});

const card = (id: string, name: string, read: PlayerCard["market"] = null): PlayerCard => ({
  player_id: id,
  club: "",
  helps: [],
  standing: {},
  this_week: null,
  range: null,
  columns: { Player: name },
  values: {},
  pickup: null,
  claim: null,
  ruled_out: false,
  expected_return: null,
  dependence: null,
  dependences: [],
  market: read,
  lineup: null,
  folded: [],
  folded_over: "",
  as_of: null,
  notes: {},
  tones: {},
  roles: { Player: "player" },
});

const target = (call: "accept" | "close" | "decline", receiving: string): Shopping["targets"][number] => ({
  call,
  idea: {
    team_id: "2",
    team: "Lizzo",
    giving: ["Coward"],
    receiving: [receiving],
    giving_ids: ["c"],
    receiving_ids: [receiving.toLowerCase()],
    playoffs: 0.6,
    playoffs_change: 0.008,
    their_playoffs_change: 0,
    points: 0.1,
    their_points: 0.2,
    playoff_points: null,
    total: 1,
    their_playoffs: 0.5,
    acceptance: null,
    pickup: "",
    form: [],
  },
  fit: [
    { name: "AST", before: 0.3, standing: "lost", change: 0.05 },
    { name: "PTS", before: 0.7, standing: "safe", change: -0.02 },
  ],
  pitch: ["Lifts their weak FT%"],
});

const route = (search: { shop?: string; team?: string } = {}) =>
  AppRoute.View({ params: { competition: "nba-yahoo", league: "L1", view: "trades" }, search });

describe("who is shopped", () => {
  it("is the sell-high whose recent games run furthest over his season", () => {
    const roster = [
      card("a", "Hot", market("sell_high", 12, 10)),
      card("c", "Coward", market("sell_high", 13.2, 9.3)),
      card("h", "Steady", market("hold", 20, 10)),
    ];

    expect(strongestSellHigh(roster)?.player_id).toBe("c");
  });

  it("is nobody where nobody is a sell-high", () => {
    expect(strongestSellHigh([card("h", "Steady", market("hold", 20, 10))])).toBeUndefined();
  });

  it("is whoever the address names, with the team it names", () => {
    expect(shopAsked(route({ shop: "x", team: "2" }))).toEqual({ player: "x", team: "2" });
  });
});

describe("what a target lifts", () => {
  it("names the categories it raises a point or more, most first", () => {
    expect(lifts(target("accept", "Daniels"))).toBe("AST +5.0 pts");
  });
});

describe("Shop a player", () => {
  it.layer(page("/nba-yahoo/L1/trades"), { buildPerTest: true })("the card", (it) => {
    it.effect("opens on the strongest sell-high and lists each target with its call, the team asked for only", () =>
      Effect.gen(function* () {
        let asked = "";

        server.use(
          http.get("*/leagues/:league/teams", () => HttpResponse.json(teams)),
          http.get("*/leagues/:league/teams/me/roster", () =>
            HttpResponse.json([card("c", "Coward", market("sell_high", 13.2, 9.3)), card("h", "Steady")]),
          ),
          http.get("*/players/:id/trades", ({ request }) => {
            asked = `${new URL(request.url).pathname}${new URL(request.url).search}`;

            const shopped: Shopping = {
              punted: [],
              player_id: "c",
              player: "Coward",
              targets: [
                {
                  ...target("accept", "Daniels"),
                  idea: {
                    ...target("accept", "Daniels").idea,
                    acceptance: {
                      likelihood: "maybe",
                      reasons: ["their lineup gains 0.02 categories a week"],
                      gap: null,
                      tolerated: null,
                    },
                  },
                },
                target("decline", "Mitchell"),
              ],
              measure: "categories",
              ranked_by: "playoffs_change",
              untouchable: false,
            };

            return HttpResponse.json(shopped);
          }),
        );

        const play = yield* HtmlPlay.make(ShopCard, { competition, league, route: route({ team: "2" }) });

        yield* play.expect(Locator.text("Daniels")).toExist();

        assert.include(asked, "/players/c/trades");

        assert.include(asked, "team_id=2");

        const text = play.root.text();

        assert.include(text, "Accept");

        assert.include(text, "Decline");

        assert.include(text, "with Lizzo");

        assert.include(text, "Sell high");

        assert.include(text, "Lifts their weak FT%");

        assert.include(text, "Maybe");
      }),
    );

    it.effect("says trades are closed in a line, not an error, when a stale page asks past the deadline", () =>
      Effect.gen(function* () {
        server.use(
          http.get("*/leagues/:league/teams", () => HttpResponse.json(teams)),
          http.get("*/leagues/:league/teams/me/roster", () => HttpResponse.json([card("c", "Coward")])),
          http.get("*/players/:id/trades", () =>
            HttpResponse.json(
              { detail: "This league takes no trades now.", code: "trading_closed", remedy: null },
              { status: 409 },
            ),
          ),
        );

        const play = yield* HtmlPlay.make(ShopCard, { competition, league, route: route({ shop: "c" }) });

        yield* play.expect(Locator.text("Trades closed")).toExist();

        assert.notInclude(play.root.text(), "takes no trades now");
      }),
    );

    it.effect("says an untouchable is not shopped", () =>
      Effect.gen(function* () {
        server.use(
          http.get("*/leagues/:league/teams", () => HttpResponse.json(teams)),
          http.get("*/leagues/:league/teams/me/roster", () => HttpResponse.json([card("c", "Coward")])),
          http.get("*/players/:id/trades", () =>
            HttpResponse.json({
              player_id: "c",
              player: "",
              targets: [],
              measure: "categories",
              ranked_by: "playoffs_change",
              untouchable: true,
            }),
          ),
        );

        const play = yield* HtmlPlay.make(ShopCard, { competition, league, route: route({ shop: "c" }) });

        yield* play.expect(Locator.text("Untouchable", { exact: false })).toExist();
      }),
    );
  });
});
