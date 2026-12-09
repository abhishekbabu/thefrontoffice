import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, expect, it } from "@effect/vitest";
import { Effect } from "effect";
import { HttpResponse } from "msw";
import type { Answer, LeagueApi } from "@/lib/queries/cache";
import type { League, PlayerCard, TeamRef } from "@/lib/types";
import { OfferCard, reason } from "@/panels/trades/offer";
import { competitionOf } from "@/test/leagues";
import { page } from "@/test/play";
import { http, server } from "@/test/server";

type OfferVerdict = Answer<LeagueApi["offer"]>;

const competition = competitionOf({ key: "nba-yahoo", evaluates_offers: true });
const league: League = { league_id: "L1", name: "GM 3", detail: "", url: "", public: false };

const teams: TeamRef[] = [
  { team_id: "1", name: "Me", detail: "", url: "", is_mine: true },
  { team_id: "2", name: "Rival", detail: "", url: "", is_mine: false },
];

const card = (id: string, name: string): PlayerCard => ({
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
  lineup: null,
  folded: [],
  folded_over: "",
  expected_return: null,
  dependence: null,
  dependences: [],
  market: null,
  as_of: null,
  notes: {},
  tones: {},
  roles: { Player: "player" },
});

const verdict = (over: Partial<OfferVerdict> = {}): OfferVerdict => ({
  call: "decline",
  idea: {
    team_id: "2",
    team: "Rival",
    giving: ["Reaves"],
    receiving: ["McDaniels"],
    giving_ids: ["r"],
    receiving_ids: ["m"],
    playoffs: 0.4,
    playoffs_change: -0.03,
    their_playoffs_change: 0.02,
    points: -0.2,
    their_points: 0.3,
    playoff_points: -0.1,
    total: -0.7,
    their_playoffs: 0.5,
    acceptance: null,
    pickup: "",
    form: [],
  },
  measure: "categories",
  decided_by: "playoffs_change",
  fit: [{ name: "REB", before: 0.3, standing: "close", change: 0.08 }],
  untouchable: ["Reaves"],
  punted: [],
  ...over,
});

describe("why the call is what it is", () => {
  it("names the odds, the weeks now and in the playoffs, and their side, in the league's measure", () => {
    const said = reason(verdict());

    expect(said).toContain("cats");

    expect(said).toContain("−0.20");

    expect(said).toContain("Rival +0.30");
  });

  it("leaves out the playoffs before they are projected", () => {
    const base = verdict();

    expect(reason({ ...base, measure: "points", idea: { ...base.idea, playoff_points: null } })).not.toContain(
      "playoffs",
    );
  });
});

describe("Got an offer?", () => {
  it.layer(page("/nba-yahoo/L1/trades"), { buildPerTest: true })("the card", (it) => {
    it.effect("asks for the players picked from both rosters and shows the call", () =>
      Effect.gen(function* () {
        let asked = "";

        server.use(
          http.get("*/leagues/:league/teams", () => HttpResponse.json(teams)),
          http.get("*/leagues/:league/teams/me/roster", () => HttpResponse.json([card("r", "Reaves")])),
          http.get("*/teams/:team/roster", () =>
            HttpResponse.json([
              {
                ...card("m", "McDaniels"),
                expected_return: { day: "2026-12-12", firm: true, source: "ESPN", status: "Out", word: "", as_of: null, url: "" },
              },
            ]),
          ),
          http.post("*/trades/offers", async ({ request }) => {
            asked = JSON.stringify(await request.json());

            return HttpResponse.json(verdict());
          }),
        );

        const play = yield* HtmlPlay.make(OfferCard, { competition, league });

        yield* play.change(HtmlLocator.label("Team"), "2");

        yield* play.change(HtmlLocator.label("They give"), "m");

        yield* play.change(HtmlLocator.label("You give"), "r");

        yield* play.click(HtmlLocator.role("button", { name: "Verdict" }));

        yield* play.expect(Locator.text("Decline")).toExist();

        assert.deepEqual(JSON.parse(asked), { team_id: "2", giving_ids: ["r"], receiving_ids: ["m"] });

        assert.include(play.root.text(), "Untouchable: Reaves");

        assert.include(play.root.text(), "REB");

        // Both sides of the deal, each with when a hurt one is due back.
        assert.include(play.root.text(), "back ~12 Dec");
      }),
    );

    it.effect("takes a player back off a side before the call", () =>
      Effect.gen(function* () {
        server.use(
          http.get("*/leagues/:league/teams", () => HttpResponse.json(teams)),
          http.get("*/leagues/:league/teams/me/roster", () => HttpResponse.json([card("r", "Reaves"), card("b", "Buzelis")])),
          http.get("*/teams/:team/roster", () => HttpResponse.json([card("m", "McDaniels")])),
        );

        const play = yield* HtmlPlay.make(OfferCard, { competition, league });

        yield* play.change(HtmlLocator.label("Team"), "2");

        yield* play.change(HtmlLocator.label("You give"), "b");

        yield* play.click(HtmlLocator.role("button", { name: "Take Buzelis off" }));

        yield* play.expect(HtmlLocator.role("button", { name: "Take Buzelis off" })).toBeAbsent();
      }),
    );

    it.effect("lists the counters worth sending back, each with its pitch, where the competition counters", () =>
      Effect.gen(function* () {
        const base = verdict();

        server.use(
          http.get("*/leagues/:league/teams", () => HttpResponse.json(teams)),
          http.get("*/leagues/:league/teams/me/roster", () => HttpResponse.json([card("r", "Reaves")])),
          http.get("*/teams/:team/roster", () => HttpResponse.json([card("m", "McDaniels")])),
          http.post("*/trades/offers", () => HttpResponse.json(base)),
          http.get("*/trades/counters", () =>
            HttpResponse.json({
              counters: [
                {
                  idea: { ...base.idea, giving: ["Reaves", "Buzelis"], receiving: ["McDaniels", "Braun"], total: 1.25 },
                  pitch: ["Lifts their weak FT%"],
                },
              ],
              measure: "categories",
              ranked_by: "total",
            }),
          ),
        );

        const play = yield* HtmlPlay.make(OfferCard, { competition: { ...competition, counters_offers: true }, league });

        yield* play.change(HtmlLocator.label("Team"), "2");

        yield* play.change(HtmlLocator.label("They give"), "m");

        yield* play.change(HtmlLocator.label("You give"), "r");

        yield* play.click(HtmlLocator.role("button", { name: "Verdict" }));

        yield* play.expect(Locator.text("Lifts their weak FT%")).toExist();

        assert.include(play.root.text(), "Give Reaves, Buzelis · get McDaniels, Braun");

        assert.include(play.root.text(), "+1.25 cats rest of season");
      }),
    );
  });
});
