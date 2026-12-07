import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { http, HttpResponse } from "msw";
import type { Competition, League, PlayerCard } from "@/lib/types";
import { Untouchables, listed } from "@/panels/settings-untouchables";
import { competitionOf } from "@/test/leagues";
import { page } from "@/test/play";
import { server } from "@/test/server";

const NFL = competitionOf({ key: "nfl-sleeper", label: "NFL" });
const FPL = competitionOf({ key: "premier-league-fpl", label: "FPL", one_squad: true });
const WORK: League = { league_id: "900", name: "Work", detail: "", url: "", public: false };
const HOME: League = { league_id: "901", name: "Home", detail: "", url: "", public: false };

const card = (player_id: string, name: string): PlayerCard => ({
  player_id,
  columns: { Player: name },
  values: {},
  pickup: null,
  claim: null,
  ruled_out: false,
  notes: {},
  tones: {},
  lineup: null,
  folded: [],
  expected_return: null,
  dependence: null,
  dependences: [],
  market: null,
  as_of: null,
  roles: { Player: "player" },
});

const TYSON = card("1", "Travis Tyson");
const BLACK = card("2", "Kaelon Black");

/** Settings' untouchables over `competitions`, each league holding `roster` with `marked` locked. */
const showing = (competitions: Competition[], leagues: League[], marked: string[]) =>
  Effect.gen(function* () {
    const posted: unknown[] = [];

    server.use(
      http.get("*/api/competitions", () => HttpResponse.json(competitions)),
      http.get("*/api/competitions/:key/leagues", () => HttpResponse.json(leagues)),
      http.get("*/roster", () => HttpResponse.json([TYSON, BLACK])),
      http.get("*/untouchables", () => HttpResponse.json({ player_ids: marked })),
      http.post("*/untouchables", async ({ request }) => {
        posted.push(await request.json());

        return HttpResponse.json({ player_ids: [...marked, BLACK.player_id] });
      }),
    );

    return { play: yield* HtmlPlay.make(Untouchables, {}), posted };
  });

describe("listed", () => {
  it("lists every league, or only the first where one squad plays them all", () => {
    assert.deepStrictEqual(listed(NFL, [WORK, HOME]), [WORK, HOME]);

    assert.deepStrictEqual(listed(FPL, [WORK, HOME]), [WORK]);
  });
});

describe("Settings' untouchables", () => {
  it.layer(page(), { buildPerTest: true })("every league", (it) => {
    it.effect("gives each league its own list", () =>
      Effect.gen(function* () {
        const { play } = yield* showing([NFL], [WORK, HOME], [TYSON.player_id]);

        yield* play.expect(HtmlLocator.role("group", { name: "NFL · Work" })).toExist();

        yield* play.expect(HtmlLocator.role("group", { name: "NFL · Home" })).toExist();
      }),
    );

    it.effect("shows one list for a squad that plays every league", () =>
      Effect.gen(function* () {
        const { play } = yield* showing([FPL], [WORK, HOME], []);

        yield* play.expect(HtmlLocator.role("group", { name: "FPL · every league" })).toExist();

        yield* play.expect(HtmlLocator.role("group", { name: "FPL · Home" })).toBeAbsent();
      }),
    );

    it.effect("marks a player from the roster, and clears one already marked", () =>
      Effect.gen(function* () {
        const { play, posted } = yield* showing([NFL], [WORK], [TYSON.player_id]);
        const league = HtmlLocator.role("group", { name: "NFL · Work" });

        yield* play
          .expect(Locator.inside(league, HtmlLocator.role("button", { name: "Untouchable: clear" })))
          .toHaveAttribute("aria-pressed", "true");

        yield* play.click(Locator.inside(league, HtmlLocator.role("button", { name: "Mark untouchable" })));

        assert.deepStrictEqual(posted, [{ player_id: BLACK.player_id, untouchable: true }]);
      }),
    );
  });
});
