import { Router } from "@effect/ui";
import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { HttpResponse } from "msw";
import { AppRoute } from "@/lib/route";
import type { Competition, League, Outlook, PlayerCard, TeamRef } from "@/lib/types";
import { RostersPanel, askedTeam } from "@/panels/Rosters";
import { actionOf } from "@/test/actions";
import { competitionOf } from "@/test/leagues";
import { page } from "@/test/play";
import { role } from "@/test/players";
import { http, server } from "@/test/server";

const competition = competitionOf({ key: "nfl-sleeper", plans_weeks: false });
const PLANNING = { ...competition, plans_weeks: true };
const league: League = { league_id: "R1", name: "Sunday Money", detail: "", url: "", public: false };

const teams: TeamRef[] = [
  { team_id: "1", name: "Me", detail: "6-4", url: "", is_mine: true },
  { team_id: "2", name: "Rival", detail: "3-7", url: "", is_mine: false },
];

const card = (id: string, name: string): PlayerCard => ({
  player_id: id,
  club: "",
  helps: [],
  standing: {},
  this_week: null,
  range: null,
  columns: { Player: name, Pos: "WR" },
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

type Week = Outlook["weeks"][number];

const week = (n: number, more: Partial<Week> = {}): Week => ({
  week: n,
  points: 120,
  missing: [],
  short_by: 0,
  short: false,
  light: [],
  heavy: false,
  provisional: false,
  fix: "",
  gain: 0,
  ...more,
});

const NO_GRID = { run_weeks: [], runs: [], clear: 0, warnings: [] };

/** A league's teams and your roster, with the weeks ahead where the competition plans them. */
function rosters(mine: PlayerCard, outlook?: Outlook, drops: readonly string[] = []) {
  server.use(
    http.get("*/leagues/:league/week", () =>
      HttpResponse.json({ actions: drops.map((drop) => actionOf({ key: `drop-${drop}`, drop })) }),
    ),
    http.get("*/leagues/:league/teams", () => HttpResponse.json(teams)),
    http.get("*/leagues/:league/teams/me/roster", () => HttpResponse.json([mine])),
    http.get("*/leagues/:league/untouchables", () => HttpResponse.json({ player_ids: ["u"] })),
    http.get("*/leagues/:league/teams/me/outlook", () => HttpResponse.json(outlook ?? null)),
    http.get("*/leagues/:league/moves/planned", () => HttpResponse.json({ moves: [], move: "waiver" })),
  );
}

/** The page at a league's roster, on `competition`. */
const opened = (at: Competition) =>
  Effect.gen(function* () {
    const route = yield* Router.currentRoute(AppRoute);

    return yield* HtmlPlay.make(RostersPanel, { competition: at, league, route });
  });

describe("Rosters", () => {
  it.layer(page("/nfl-sleeper/R1/rosters"), { buildPerTest: true })("a league's rosters", (it) => {
    it.effect("opens on yours and shows anybody else's from the team picker", () =>
      Effect.gen(function* () {
        rosters(card("a", "Lamb"));

        server.use(
          http.get("*/teams/:team/roster", ({ params }) =>
            HttpResponse.json(params["team"] === "me" ? [card("a", "Lamb")] : [card("b", "Nacua")]),
          ),
        );

        const play = yield* opened(competition);

        assert.include(play.root.text(), "Lamb");

        // The record is the league table's; the card names the team and counts its players.
        assert.include(play.root.text(), "1 players");

        assert.notInclude(play.root.text(), "6-4");

        yield* play.change(HtmlLocator.label("Team"), "2");

        // The team is in the address, which the shell hands back as the route.
        const route = yield* Router.currentRoute(AppRoute);

        assert.strictEqual(askedTeam(route), "2");

        play.root.setProps({ competition, league, route });

        yield* play.expect(Locator.text("Nacua")).toExist();

        assert.notInclude(play.root.text(), "Lamb");
      }),
    );

    it.effect("lists only the weeks somebody misses", () =>
      Effect.gen(function* () {
        rosters(card("a", "Lamb"), {
          ...NO_GRID,
          usual: 120,
          measure: "proj",
          weeks: [week(12), week(13, { missing: ["Josh Allen (bye)"] }), week(14)],
        });

        const text = (yield* opened(PLANNING)).root.text();

        assert.include(text, "Week 13");

        assert.notInclude(text, "Week 12");

        assert.notInclude(text, "Week 14");
      }),
    );

    it.effect("says one line when nobody misses a week", () =>
      Effect.gen(function* () {
        rosters(card("a", "Lamb"), { ...NO_GRID, usual: 120, measure: "proj", weeks: [week(12), week(13), week(14)] });

        const text = (yield* opened(PLANNING)).root.text();

        assert.include(text, "through week 14");

        assert.notInclude(text, "Week 12");
      }),
    );

    it.effect("counts a basketball week in games, and lists a light or heavy one with its stream", () =>
      Effect.gen(function* () {
        rosters(card("a", "Brunson"), {
          usual: 40.5,
          ...NO_GRID,
          measure: "games",
          weeks: [
            week(6, { points: 40 }),
            week(7, { points: 34, short: true, short_by: 6.5, light: ["Jalen Brunson (2 games)"] }),
            week(8, { points: 40, heavy: true, fix: "Pick up Kris Dunn (PG, LAC, 4 games), drop Coby White (2 games)", gain: 2 }),
            week(9, { points: 40, provisional: true }),
          ],
        });

        const text = (yield* opened(PLANNING)).root.text();

        assert.notInclude(text, "Week 6");

        assert.include(text, "34 games");

        assert.include(text, "Jalen Brunson (2 games)");

        assert.include(text, "heavy");

        assert.include(text, "Kris Dunn");

        assert.include(text, "+2 games");

        assert.include(text, "Week 9");

        assert.include(text, "provisional");
      }),
    );

    it.effect("shows FPL's weeks ahead as a fixture grid of only the players to watch", () =>
      Effect.gen(function* () {
        const fpl = competitionOf({ key: "premier-league-fpl", plans_weeks: true });

        rosters(card("a", "Haaland"), {
          usual: null,
          measure: "proj",
          weeks: [],
          run_weeks: [11, 12],
          runs: [
            {
              player_id: "a",
              player: "Haaland",
              detail: "FWD · MCI",
              weeks: [
                { week: 11, games: [{ opponent: "ARS", home: false, difficulty: 5 }] },
                { week: 12, games: [] },
              ],
              flags: ["blank GW12"],
            },
          ],
          clear: 14,
          warnings: [{ label: "GW12", value: "1 blank: Haaland", tone: "warning", url: "", better: null, hint: "" }],
        });

        const text = (yield* opened(fpl)).root.text();

        assert.include(text, "1 to watch");

        assert.include(text, "ARS A 5");

        assert.include(text, "blank GW12");

        assert.include(text, "1 blank: Haaland");

        assert.include(text, "14 others");
      }),
    );

    it.effect("dates each return beside the roster, with whom it moves", () =>
      Effect.gen(function* () {
        rosters({ ...card("m", "Michael Mayer"), dependence: role("boosted"), dependences: [role("boosted")] });

        const play = yield* opened(competition);

        yield* play.expect(Locator.text("Returns")).toExist();

        assert.include(play.root.text(), "Michael Mayer hangs on");

        assert.include(play.root.text(), "Brock Bowers");

        assert.include(play.root.text(), "Mayer loses work");
      }),
    );

    it.effect("plans your player's drop for the day his teammate is back, and lists it to forget", () =>
      Effect.gen(function* () {
        rosters({ ...card("m", "Michael Mayer"), dependence: role("boosted"), dependences: [role("boosted")] });

        const sent: unknown[] = [];

        const move = {
          move_id: "p1",
          day: "2026-12-12",
          drop_id: "m",
          drop_name: "Michael Mayer",
          add_id: "",
          add_name: "",
          returning: "Brock Bowers",
        };

        server.use(
          http.post("*/leagues/:league/moves/planned", async ({ request }) => {
            sent.push(await request.json());

            return HttpResponse.json({ moves: [move], move: "waiver" });
          }),
          http.delete("*/leagues/:league/moves/planned/:move", () => HttpResponse.json({ moves: [], move: "waiver" })),
        );

        const play = yield* opened(competition);

        yield* play.click(HtmlLocator.role("button", { name: "Plan: drop Michael Mayer 12 Dec" }));

        yield* play.expect(Locator.text("Planned")).toExist();

        assert.deepStrictEqual(sent, [
          { day: "2026-12-12", drop_id: "m", drop_name: "Michael Mayer", returning: "Brock Bowers" },
        ]);

        yield* play.click(HtmlLocator.role("button", { name: "Forget: Drop Michael Mayer" }));

        yield* play.expect(Locator.text("None planned")).toExist();
      }),
    );

    it.effect("plans an add found by name and a drop from your roster, then changes its day", () =>
      Effect.gen(function* () {
        rosters(card("m", "Michael Mayer"));

        const sent: { method: string; body: unknown }[] = [];

        const planned = {
          move_id: "p1",
          day: "2027-01-05",
          drop_id: "m",
          drop_name: "Michael Mayer",
          add_id: "f1",
          add_name: "Theo Fortt",
          returning: "",
          void: "",
          done: null,
        };

        server.use(
          http.get("*/leagues/:league/players", () =>
            HttpResponse.json([{ player_id: "f1", name: "Theo Fortt", detail: "TE · LV" }]),
          ),
          http.post("*/leagues/:league/moves/planned", async ({ request }) => {
            sent.push({ method: "POST", body: await request.json() });

            return HttpResponse.json({ moves: [planned], move: "waiver" });
          }),
          http.put("*/leagues/:league/moves/planned/:move", async ({ request }) => {
            sent.push({ method: "PUT", body: await request.json() });

            return HttpResponse.json({ moves: [{ ...planned, day: "2027-01-09" }], move: "waiver" });
          }),
        );

        const play = yield* opened(competition);

        yield* play.click(HtmlLocator.role("button", { name: "Plan a move" }));

        yield* play.type(HtmlLocator.label("Day to make the move"), "2027-01-05");

        yield* play.type(HtmlLocator.label("Add: find a player"), "fortt");

        yield* play.click(HtmlLocator.role("button", { name: /Theo Fortt/ }));

        yield* play.change(HtmlLocator.label("Drop: one of yours"), "m");

        yield* play.click(HtmlLocator.role("button", { name: "Plan move" }));

        yield* play.expect(Locator.text("1 planned")).toExist();

        yield* play.click(HtmlLocator.role("button", { name: "Change: Add Theo Fortt, drop Michael Mayer" }));

        yield* play.type(HtmlLocator.label("Day to make the move"), "2027-01-09");

        yield* play.click(HtmlLocator.role("button", { name: "Save plan" }));

        yield* play.expect(Locator.text("Sat 9 Jan")).toExist();

        assert.deepStrictEqual(sent, [
          {
            method: "POST",
            body: { day: "2027-01-05", drop_id: "m", drop_name: "Michael Mayer", add_id: "f1", add_name: "Theo Fortt", returning: "" },
          },
          {
            method: "PUT",
            body: { day: "2027-01-09", drop_id: "m", drop_name: "Michael Mayer", add_id: "f1", add_name: "Theo Fortt", returning: "" },
          },
        ]);
      }),
    );

    it.effect("keeps a move the rosters overtook, struck and saying why it is void", () =>
      Effect.gen(function* () {
        rosters(card("a", "Lamb"));

        const move = {
          move_id: "p1",
          day: "2026-12-12",
          drop_id: "m",
          drop_name: "Michael Mayer",
          add_id: "",
          add_name: "",
          returning: "",
          void: "Michael Mayer is no longer on your roster.",
          done: null,
        };

        server.use(http.get("*/leagues/:league/moves/planned", () => HttpResponse.json({ moves: [move], move: "waiver" })));

        const play = yield* opened(competition);

        yield* play.expect(Locator.text("void: Michael Mayer is no longer on your roster.")).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: "Forget: Drop Michael Mayer" })).toExist();
      }),
    );

    it.effect("says a move you carried out is done, and when, rather than void", () =>
      Effect.gen(function* () {
        rosters(card("a", "Lamb"));

        const move = {
          move_id: "p1",
          day: "2026-12-12",
          drop_id: "m",
          drop_name: "Michael Mayer",
          add_id: "",
          add_name: "",
          returning: "",
          void: "",
          done: "2026-12-12",
        };

        server.use(http.get("*/leagues/:league/moves/planned", () => HttpResponse.json({ moves: [move], move: "waiver" })));

        const play = yield* opened(competition);

        yield* play.expect(Locator.text("done 12 Dec")).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: "Change: Drop Michael Mayer" })).toBeAbsent();
      }),
    );

    it.effect("shows no return calendar with nobody out", () =>
      Effect.gen(function* () {
        rosters(card("a", "Lamb"));

        const play = yield* opened(competition);

        yield* play.expect(Locator.text("Lamb")).toExist();

        assert.notInclude(play.root.text(), "Returns");
      }),
    );

    it.effect("carries a lock on each of yours marked untouchable", () =>
      Effect.gen(function* () {
        rosters(card("u", "Tyson"));

        const play = yield* opened(competition);

        assert.lengthOf(play.root.all(Locator.attr("aria-label", "Untouchable")), 1);
      }),
    );

    it.effect("says what the team shown is short of, where the competition reads needs", () =>
      Effect.gen(function* () {
        rosters(card("a", "Lamb"));

        server.use(
          http.get("*/teams/needs", () =>
            HttpResponse.json([
              { team_id: "1", team: "Me", is_mine: true, format: "points", weak: ["QB"], spare: ["WR"], crunch: [] },
              { team_id: "2", team: "Rival", is_mine: false, format: "points", weak: ["TE"], spare: [], crunch: [] },
            ]),
          ),
        );

        const play = yield* opened({ ...competition, reads_needs: true });

        yield* play.expect(Locator.text("Short: QB · Spare: WR")).toExist();

        assert.notInclude(play.root.text(), "TE");
      }),
    );

    it.effect("flags a strong call and the to-do list's drop, and lists both to act on", () =>
      Effect.gen(function* () {
        const market = (strong: boolean) => ({
          call: "sell_high" as const,
          recent: 17.7,
          season: 12.0,
          prior: 13.5,
          inflated: false,
          measure: "value",
          trend: "up" as const,
          strong,
          trading: true,
          label: "Sell high",
          reasons: "17.7 value lately · 12.0 season",
        });

        const sell = { ...card("s", "Anunoby"), columns: { Player: "Anunoby", Trade: "Sell high" }, market: market(true) };

        const lean = { ...card("l", "Spencer"), columns: { Player: "Spencer", Trade: "" }, market: market(false) };

        const drop = { ...card("d", "Gobert"), columns: { Player: "Gobert", Trade: "" } };

        rosters(roled(sell), undefined, ["d"]);

        server.use(http.get("*/leagues/:league/teams/me/roster", () => HttpResponse.json([sell, lean, drop].map(roled))));

        const play = yield* opened(competition);

        yield* play.expect(Locator.text("Act on")).toExist();

        // A chip in the table and a line to act on, each: the lean gets neither.
        assert.lengthOf(play.root.all(Locator.text("Sell high", { exact: true })), 2);

        assert.lengthOf(play.root.all(Locator.text("Drop", { exact: true })), 2);

        assert.include(play.root.text(), "12.0 → 17.7 value");
      }),
    );

    it.effect("groups a phone's roster into starting, bench and out", () =>
      Effect.gen(function* () {
        rosters(card("a", "Lamb"));

        const rows = [
          { ...card("a", "Lamb"), lineup: "starter" as const },
          { ...card("b", "Nacua"), lineup: "bench" as const },
          { ...card("c", "Chet"), lineup: "reserve" as const, ruled_out: true },
        ];

        server.use(http.get("*/leagues/:league/teams/me/roster", () => HttpResponse.json(rows)));

        const text = (yield* opened(competition)).root.text();

        assert.include(text, "Starting · 1");

        assert.include(text, "Bench · 1");

        assert.include(text, "Out · 1");
      }),
    );

    it.effect("folds the per-stat columns behind a toggle, and says their window once shown", () =>
      Effect.gen(function* () {
        const over = "Last 30 days, a game";

        rosters({ ...card("a", "Lamb"), columns: { Player: "Lamb", Value: "9.1", PTS: "20.1" }, folded: ["PTS"], folded_over: over });

        const play = yield* opened(competition);

        yield* play.expect(Locator.text("Value")).toExist();

        yield* play.expect(Locator.text("PTS")).toBeAbsent();

        assert.notInclude(play.root.text(), over);

        yield* play.click(HtmlLocator.role("button", { name: "Stats" }));

        yield* play.expect(Locator.text("PTS")).toExist();

        assert.include(play.root.text(), over);
      }),
    );

    it.effect("keeps an empty plan list to one line", () =>
      Effect.gen(function* () {
        rosters(card("a", "Lamb"));

        const play = yield* opened(competition);

        yield* play.expect(Locator.text("Plans (0)")).toExist();
      }),
    );
  });
});

/** A row whose Trade column carries its role, as the server's do. */
const roled = (row: PlayerCard): PlayerCard => ({ ...row, roles: { Player: "player", Trade: "market" } });
