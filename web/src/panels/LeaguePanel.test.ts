import { Router } from "@effect/ui";
import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect, Option } from "effect";
import { http, HttpResponse } from "msw";
import { AppRoute } from "@/lib/route";
import type { LeagueSchedule } from "@/lib/types";
import { LeaguePanel } from "@/panels/LeaguePanel";
import { competitionOf, leagueOf } from "@/test/leagues";
import { page } from "@/test/play";
import { server } from "@/test/server";

const NFL = competitionOf({ key: "nfl-sleeper" });
const LEAGUE = leagueOf("L1");
const AT = "/nfl-sleeper/L1/league";

const standing = (rank: number, name: string, team_id: string, extra: Partial<LeagueSchedule["standings"][number]> = {}) => ({
  rank,
  name,
  team_id,
  detail: "",
  record: "",
  points: "100",
  points_against: "",
  playoffs: "",
  waiver_budget: "",
  waiver_order: "",
  is_mine: false,
  ...extra,
});

function answering(standings: LeagueSchedule["standings"]) {
  const schedule: LeagueSchedule = { headline: [], season: [], standings, matches: [], activity: [] };

  server.use(http.get("*/season", () => HttpResponse.json(schedule)));
}

const opened = (competition = NFL) =>
  Effect.gen(function* () {
    const route = Option.getOrThrow(AppRoute.parse(AT));

    return yield* HtmlPlay.make(LeaguePanel, { competition, league: LEAGUE, route });
  });

const table = opened();

const need = (team_id: string, weak: string[], spare: string[], crunch: { player_id: string; name: string; detail: string }[] = []) => ({
  team_id,
  team: `Team ${team_id}`,
  is_mine: false,
  format: "points",
  weak,
  spare,
  crunch,
});

describe("the league table", () => {
  it.layer(page(AT), { buildPerTest: true })("a row", (it) => {
    it.effect("opens that team's roster", () =>
      Effect.gen(function* () {
        answering([standing(1, "Rival", "4", { is_mine: false }), standing(2, "Mine", "5", { is_mine: true })]);

        const play = yield* table;

        yield* play.click(HtmlLocator.role("button", { name: /Rival/ }));

        const router = yield* Router.Router;

        assert.strictEqual(router.location().url, "/nfl-sleeper/L1/rosters?team=4");
      }),
    );

    it.effect("shows only the columns the league fills, and marks your own team in words", () =>
      Effect.gen(function* () {
        answering([standing(1, "Rival", "4"), standing(2, "Mine", "5", { is_mine: true, waiver_budget: "$40" })]);

        const play = yield* table;

        const heads = play.root.all(HtmlLocator.role("columnheader")).map(Locator.textOf);

        assert.deepStrictEqual(heads, ["#", "Team", "Pts", "FAAB"]);

        assert.include(play.root.text(), "Mineyou");
      }),
    );

    it.effect("leaves points out where no team has any, as in a league won on categories", () =>
      Effect.gen(function* () {
        answering([standing(1, "Rival", "4", { points: "", record: "5-1" }), standing(2, "Mine", "5", { points: "", record: "4-2" })]);

        const play = yield* table;

        const heads = play.root.all(HtmlLocator.role("columnheader")).map(Locator.textOf);

        assert.deepStrictEqual(heads, ["#", "Team", "Record"]);
      }),
    );

    it.effect("says what each team needs, where the competition reads needs", () =>
      Effect.gen(function* () {
        answering([standing(1, "Rival", "4"), standing(2, "Mine", "5", { is_mine: true })]);

        server.use(
          http.get("*/teams/needs", () =>
            HttpResponse.json([
              need("4", ["QB", "TE", "K"], ["WR"], [{ player_id: "x", name: "Lamb", detail: "back ~12 Dec" }]),
              need("5", [], []),
            ]),
          ),
        );

        const play = yield* opened({ ...NFL, reads_needs: true });

        yield* play.expect(Locator.text("Short QB, TE… · Spare WR · 1 no room")).toExist();

        const full = play.root.all(Locator.attr("aria-label", "Team 4: Short: QB, TE, K · Spare: WR · No room: Lamb back ~12 Dec"));

        assert.lengthOf(full, 1);

        const heads = play.root.all(HtmlLocator.role("columnheader")).map(Locator.textOf);

        assert.include(heads, "Needs");
      }),
    );

    it.effect("leaves needs out where the competition does not read them", () =>
      Effect.gen(function* () {
        answering([standing(1, "Rival", "4")]);

        server.use(http.get("*/teams/needs", () => HttpResponse.json([need("4", ["QB"], [])])));

        const play = yield* table;

        const heads = play.root.all(HtmlLocator.role("columnheader")).map(Locator.textOf);

        assert.notInclude(heads, "Needs");
      }),
    );

    it.effect("says there is no table where the league has none", () =>
      Effect.gen(function* () {
        answering([]);

        const play = yield* table;

        assert.include(play.root.text(), "No table");
      }),
    );
  });
});
