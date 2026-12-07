import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { http, HttpResponse } from "msw";
import { shopping } from "@/components/league/drawer/actions";
import { verdictReason } from "@/components/league/drawer/verdict";
import { Drawers, playerDrawer, type DrawerState } from "@/components/league/drawers";
import type { PlayerCard, PlayerDetail } from "@/lib/types";
import { actionOf } from "@/test/actions";
import { bidsOf, profileOf, profilesOf } from "@/test/managers";
import { competitionOf, leagueOf } from "@/test/leagues";
import { page } from "@/test/play";
import { playerDetail, role } from "@/test/players";
import { server } from "@/test/server";

const NFL = competitionOf({ key: "nfl-sleeper" });
const LEAGUE = leagueOf("900");

const ALLEN: PlayerDetail = playerDetail({
  player_id: "17",
  name: "Josh Allen",
  position: "QB",
  team: "BUF",
  team_name: "Buffalo Bills",
  headline: "24.1",
  headline_label: "proj pts",
});

/** Him as a row of your roster. */
const ALLEN_CARD: PlayerCard = {
  player_id: ALLEN.player_id,
  club: "",
  helps: [],
  range: null,
  standing: {},
  this_week: null,
  columns: { Player: ALLEN.name },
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
};

const PROJECTED = { label: "Projected", value: "24.1", tone: "neutral", url: "", better: null, hint: "" } as const;

const drawer = HtmlLocator.role("dialog", { name: "Josh Allen" });

/** The server, answering for his drawer on `detail`, each of `tabs` its own read, and `roster` as yours. */
function answering(detail: PlayerDetail, tabs: Record<string, PlayerDetail> = {}, roster: PlayerCard[] = []) {
  server.use(
    http.get("*/players/:id/tabs/:tab", ({ params }) => HttpResponse.json(tabs[String(params["tab"])])),
    http.get("*/players/:id", () => HttpResponse.json(detail)),
    http.get("*/roster", () => HttpResponse.json(roster)),
    http.get("*/untouchables", () => HttpResponse.json({ player_ids: [] })),
    http.get("*/plans", () => HttpResponse.json({ moves: [], move: "waiver" })),
    http.get("*/competitions", () => HttpResponse.json([{ ...NFL, finds_trades: true, shops_players: true }])),
    http.get("*/week", () => HttpResponse.json({ actions: [] })),
    http.get("*/free-agents", () => HttpResponse.json({ players: [], picks: [] })),
    http.get("*/trades/window", () => HttpResponse.json({ open: true, closed_because: null, deadline: null })),
  );
}

/** His drawer, open as the page opened it. */
const opened = (open: DrawerState = playerDrawer(ALLEN.player_id)) =>
  HtmlPlay.make(Drawers, { competition: NFL.key, league: LEAGUE.league_id, open });

describe("the player drawer", () => {
  it.layer(page(), { buildPerTest: true })("reading him", (it) => {
    it.effect("shows one tab at a time, offers only tabs with something in them, and names his owner", () =>
      Effect.gen(function* () {
        answering({
          ...ALLEN,
          owner: "Rival",
          tabs: ["This week", "History", "News"],
          groups: [
            { title: "Week 11", tab: "", note: "", stats: [PROJECTED] },
            {
              title: "Moves",
              tab: "History",
              note: "",
              stats: [{ label: "Draft", value: "Round 1", tone: "neutral", url: "", better: null, hint: "" }],
            },
            { title: "Latest news", tab: "News", note: "", stats: [] },
          ],
        });

        const play = yield* opened();

        const tabs = play.root.all(Locator.inside(drawer, HtmlLocator.role("tab"))).map(Locator.textOf);

        assert.deepStrictEqual(tabs, ["This week", "History"]);

        yield* play.expect(Locator.inside(drawer, Locator.text("Rival"))).toExist();

        yield* play.expect(Locator.inside(drawer, Locator.text("Projected"))).toExist();

        yield* play.expect(Locator.inside(drawer, Locator.text("Round 1"))).toBeAbsent();

        yield* play.click(HtmlLocator.role("tab", { name: "History" }));

        yield* play.expect(Locator.inside(drawer, Locator.text("Round 1"))).toExist();

        yield* play.expect(Locator.inside(drawer, Locator.text("Projected"))).toBeAbsent();
      }),
    );

    it.effect("sets each fact under his name as its label over its value, and his status in words", () =>
      Effect.gen(function* () {
        answering({ ...ALLEN, rank: "QB3", owner: "Rival", note: "Questionable", tone: "warning" });

        const play = yield* opened();

        assert.deepStrictEqual(facts(play.root), { "proj pts": "24.1", "Pos rank": "QB3", Owner: "Rival" });

        yield* play.expect(Locator.inside(drawer, Locator.text("Questionable"))).toExist();
      }),
    );

    it.effect("says when his note was last updated, where the server dates it", () =>
      Effect.gen(function* () {
        answering({ ...ALLEN, note: "Limited in practice", note_date: "22 Nov", tone: "warning" });

        const play = yield* opened();

        assert.include(Locator.textOf(play.root.all(drawer)[0] ?? {}), "Limited in practice · 22 Nov");
      }),
    );

    it.effect("names each teammate his role hangs on under his name, its figures on focus", () =>
      Effect.gen(function* () {
        answering({ ...ALLEN, dependences: [role("boosted"), role("leans")] });

        const play = yield* opened();

        yield* play
          .expect(Locator.inside(drawer, HtmlLocator.role("button", { name: /^Boosted: Bowers out, back ~12 Dec\./ })))
          .toExist();

        yield* play.expect(Locator.inside(drawer, HtmlLocator.role("button", { name: /^Needs Bowers\./ }))).toExist();
      }),
    );

    it.effect("sets each projection source's record on him beside his projection", () =>
      Effect.gen(function* () {
        answering({ ...ALLEN, track_record: [{ source: "Sleeper", games: 6, miss: 4.66, lean: -0.47 }] });

        const play = yield* opened();

        assert.deepStrictEqual(facts(play.root), { "proj pts": "24.1", "Sleeper miss, last 6": "±4.7 · -47%" });
      }),
    );

    it.effect("leads with the call on his price as a verdict, rather than as one more fact", () =>
      Effect.gen(function* () {
        const market = {
          call: "sell_high",
          recent: 24.1,
          season: 18,
          prior: 17.2,
          inflated: false,
          measure: "pts",
          trend: "up",
          strong: true,
          trading: true,
          label: "Sell high",
          reasons: "24.1 pts lately · 18.0 season · 17.2 last season",
        } as const;

        answering({ ...ALLEN, market });

        const play = yield* opened();

        assert.deepStrictEqual(facts(play.root), { "proj pts": "24.1" });

        yield* play.expect(Locator.inside(drawer, Locator.text("Sell high"))).toExist();

        yield* play.expect(Locator.inside(drawer, Locator.text(verdictReason({ market, dependences: [] })))).toExist();
      }),
    );

    it.effect("puts his newest headline and its age under the verdict", () =>
      Effect.gen(function* () {
        const published = new Date(Date.now() - 2 * 3_600_000).toISOString();

        answering({ ...ALLEN, latest: { text: "Allen limited in practice", url: "https://espn/1", published } });

        const play = yield* opened();

        yield* play.expect(Locator.inside(drawer, Locator.text("Latest · 2h ago"))).toExist();

        yield* play.expect(HtmlLocator.role("link", { name: "Allen limited in practice" })).toHaveAttribute("href", "https://espn/1");
      }),
    );

    it.effect("reads his headline from his news tab where that tab is read on its own", () =>
      Effect.gen(function* () {
        const published = new Date().toISOString();
        const news = { ...ALLEN, latest: { text: "Allen returns", url: "", published } };

        answering({ ...ALLEN, tabs: ["This week", "News"], deferred: ["News"], news_tab: "News" }, { News: news });

        const play = yield* opened();

        yield* play.expect(Locator.inside(drawer, Locator.text("Allen returns"))).toExist();
      }),
    );

    it.effect("sums his playoff run beside his projection, and lists each period under it", () =>
      Effect.gen(function* () {
        answering({
          ...ALLEN,
          playoff_run: {
            periods: [
              { label: "W15", games: 1, detail: "@ KC, 3rd-toughest" },
              { label: "W16", games: 0, detail: "bye" },
            ],
            games: 1,
            strength: 0.47,
            summary: "3rd-toughest · W16 bye",
          },
        });

        const play = yield* opened();

        assert.deepStrictEqual(facts(play.root), { "proj pts": "24.1", Playoffs: "3rd-toughest · W16 bye" });

        yield* play.expect(Locator.inside(drawer, Locator.text("W15 @ KC, 3rd-toughest · W16 bye"))).toExist();
      }),
    );

    it.effect("says why there is no figure, and shows only the facts he has", () =>
      Effect.gen(function* () {
        answering({ ...ALLEN, headline: "", headline_label: "Not projected in week 11", owner: "Free agent" });

        const play = yield* opened();

        assert.deepStrictEqual(facts(play.root), { Owner: "Free agent" });

        yield* play.expect(Locator.inside(drawer, Locator.text("Not projected in week 11"))).toExist();
      }),
    );

    it.effect("offers a deferred tab before it is read, and shows what its own read holds once opened", () =>
      Effect.gen(function* () {
        const seasons = playerDetail({
          ...ALLEN,
          tables: [
            {
              title: "By season",
              tab: "Seasons",
              columns: ["2025-26"],
              rows: [{ label: "PTS", values: ["14.8"], tone: "neutral", better: "higher", best: [] }],
              absent: "N/A",
            },
          ],
        });

        answering(
          playerDetail({
            ...ALLEN,
            tabs: ["This week", "Seasons", "News"],
            deferred: ["Seasons", "News"],
            groups: [{ title: "Week 11", tab: "", note: "", stats: [PROJECTED] }],
          }),
          { Seasons: seasons, News: playerDetail({ ...ALLEN }) },
        );

        const play = yield* opened();

        const tabs = play.root.all(Locator.inside(drawer, HtmlLocator.role("tab"))).map(Locator.textOf);

        assert.deepStrictEqual(tabs, ["This week", "Seasons", "News"]);

        yield* play.click(HtmlLocator.role("tab", { name: "Seasons" }));

        yield* play.expect(Locator.inside(drawer, Locator.text("2025-26"))).toExist();

        yield* play.expect(Locator.inside(drawer, Locator.text("Projected"))).toBeAbsent();

        yield* play.click(HtmlLocator.role("tab", { name: "News" }));

        yield* play.expect(Locator.inside(drawer, Locator.text("No news on record."))).toExist();
      }),
    );
  });

  it.layer(page(), { buildPerTest: true })("his history", (it) => {
    it.effect("opens a move on his history the way Activity does", () =>
      Effect.gen(function* () {
        answering(
          playerDetail({
            ...ALLEN,
            tabs: ["This week", "History"],
            moves_tab: "History",
            groups: [{ title: "Week 11", tab: "", note: "", stats: [PROJECTED] }],
            moves: [
              {
                when: "19 Sep",
                who: "Rival ↔ Me",
                what: "Trade",
                detail: "+Josh Allen · +Bad RB",
                is_mine: true,
                is_opponent: false,
                bid: "",
                bid_value: null,
                at: null,
                moves: [
                  { player_id: "17", player: "Josh Allen", position: "QB", team: "BUF", change: "added", manager: "Me", team_id: "" },
                  { player_id: "rb2", player: "Bad RB", position: "RB", team: "MIA", change: "added", manager: "Rival", team_id: "" },
                ],
              },
            ],
          }),
        );

        const play = yield* opened();

        yield* play.click(HtmlLocator.role("tab", { name: "History" }));

        yield* play.click(Locator.inside(drawer, HtmlLocator.role("button", { name: /Trade/ })));

        const asked = play.root.emitted.at(-1);

        assert.strictEqual(asked?._tag === "RequestedOpen" && asked.open.kind, "move");

        if (asked?._tag !== "RequestedOpen") return;

        play.root.setProps({ competition: NFL.key, league: LEAGUE.league_id, open: asked.open });

        yield* play.expect(
          Locator.inside(HtmlLocator.role("dialog", { name: "Trade by Rival ↔ Me" }), Locator.text("To Rival")),
        ).toExist();
      }),
    );
  });

  it.layer(page(), { buildPerTest: true })("untouchable", (it) => {
    it.effect("offers no untouchable mark on a player who is not yours", () =>
      Effect.gen(function* () {
        answering(ALLEN);

        const play = yield* opened();

        yield* play.expect(drawer).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: "Mark untouchable" })).toBeAbsent();
      }),
    );

    it.effect("marks one of yours untouchable on the server, and the lock and its name say so", () =>
      Effect.gen(function* () {
        const sent: unknown[] = [];

        answering(ALLEN, {}, [ALLEN_CARD]);

        server.use(
          http.post("*/untouchables", async ({ request }) => {
            sent.push(await request.json());

            return HttpResponse.json({ player_ids: [ALLEN.player_id] });
          }),
        );

        const play = yield* opened();

        yield* play.click(HtmlLocator.role("button", { name: "Mark untouchable" }));

        assert.deepStrictEqual(sent, [{ player_id: ALLEN.player_id, untouchable: true }]);

        yield* play.expect(HtmlLocator.role("button", { name: "Untouchable: clear" })).toHaveAttribute("aria-pressed", "true");

        // An untouchable is never shopped.
        yield* play.expect(HtmlLocator.role("link", { name: "Shop him" })).toBeAbsent();
      }),
    );
  });

  it.layer(page(), { buildPerTest: true })("a player to bring in", (it) => {
    it.effect("opens on the to-do list's verdict on adding him: what for, why, and who goes", () =>
      Effect.gen(function* () {
        const add = actionOf({
          key: "add-allen",
          pickup: "keeper",
          reason: "Starting again; 34.1 minutes over his last 5.",
          players: [
            { side: "in", player_id: ALLEN.player_id, name: ALLEN.name, position: "QB", team: "BUF", held: "free agent", figures: [], as_of: null },
            { side: "out", player_id: "9", name: "Bench Guy", position: "QB", team: "NYJ", held: "bench", figures: [], as_of: null },
          ],
        });

        answering({ ...ALLEN, available: true });

        server.use(
          http.get("*/week", () => HttpResponse.json({ actions: [add] })),
          // He is nobody's, so his drawer offers to watch him.
          http.get("*/watchlist", () => HttpResponse.json({ player_ids: [] })),
          http.get("*/free-agents", () => HttpResponse.json({ players: [], picks: [] })),
        );

        const play = yield* opened();

        yield* play.expect(Locator.inside(drawer, Locator.text("Keeper"))).toExist();

        yield* play.expect(Locator.inside(drawer, Locator.text(`${add.reason} Drop Bench Guy.`))).toExist();
      }),
    );

    it.effect("says how a rival owner plays beside his name: style and trades", () =>
      Effect.gen(function* () {
        answering({ ...ALLEN, owner: "P Giddey" });

        server.use(
          http.get("*/competitions", () => HttpResponse.json([{ ...NFL, profiles_managers: true }])),
          http.get("*/teams/managers", () =>
            HttpResponse.json(profilesOf([profileOf("P Giddey", { style: "dealer", trades: 4 })])),
          ),
        );

        const play = yield* opened();

        yield* play.expect(Locator.inside(drawer, Locator.text("P Giddey · dealer, 4 trades"))).toExist();
      }),
    );

    it.effect("closes the verdict on adding him with what to bid, where blind bids decide waivers", () =>
      Effect.gen(function* () {
        answering({ ...ALLEN, available: true });

        server.use(
          http.get("*/competitions", () => HttpResponse.json([{ ...NFL, profiles_managers: true }])),
          http.get("*/teams/managers", () => HttpResponse.json(profilesOf([], [bidsOf("QB", { suggested: 14 })]))),
          http.get("*/watchlist", () => HttpResponse.json({ player_ids: [] })),
        );

        const play = yield* opened();

        yield* play.expect(Locator.inside(drawer, Locator.text("Bid $14"))).toExist();
      }),
    );
  });

  it.layer(page(), { buildPerTest: true })("acting on him", (it) => {
    it.effect("shops one of yours on the Trades page", () =>
      Effect.gen(function* () {
        answering(ALLEN, {}, [ALLEN_CARD]);

        const play = yield* opened();

        yield* play
          .expect(HtmlLocator.role("link", { name: "Shop him" }))
          .toHaveAttribute("href", shopping(NFL.key, LEAGUE.league_id, ALLEN.player_id));
      }),
    );

    it.effect("shops no one once the league takes no trades", () =>
      Effect.gen(function* () {
        answering(ALLEN, {}, [ALLEN_CARD]);

        server.use(
          http.get("*/trades/window", () =>
            HttpResponse.json({ open: false, closed_because: "deadline_passed", deadline: "2026-11-22" }),
          ),
        );

        const play = yield* opened();

        yield* play.expect(HtmlLocator.role("button", { name: /Plan a move/ })).toExist();

        yield* play.expect(HtmlLocator.role("link", { name: "Shop him" })).toBeAbsent();
      }),
    );

    it.effect("shops no one who is not yours", () =>
      Effect.gen(function* () {
        answering(ALLEN);

        const play = yield* opened();

        yield* play.expect(drawer).toExist();

        yield* play.expect(HtmlLocator.role("link", { name: "Shop him" })).toBeAbsent();
      }),
    );

    it.effect("offers to compare anyone, saying whether he is in the comparison", () =>
      Effect.gen(function* () {
        answering(ALLEN);

        const play = yield* opened();

        yield* play.expect(HtmlLocator.role("button", { name: "Compare" })).toHaveAttribute("aria-pressed", "false");
      }),
    );

    it.effect("opens a plan with him from the actions", () =>
      Effect.gen(function* () {
        answering({ ...ALLEN, owner: "Me" }, {}, [ALLEN_CARD]);

        const play = yield* opened();

        yield* play.click(HtmlLocator.role("button", { name: "Plan a move" }));

        yield* play.expect(HtmlLocator.label("Day to make the move")).toExist();
      }),
    );
  });

  it.layer(page(), { buildPerTest: true })("planning", (it) => {
    it.effect("plans dropping one of yours on a day, and lists his planned moves to forget", () =>
      Effect.gen(function* () {
        const sent: unknown[] = [];

        const move = {
          move_id: "p1",
          day: "2027-01-05",
          drop_id: ALLEN.player_id,
          drop_name: ALLEN.name,
          add_id: "",
          add_name: "",
          returning: "",
          void: "",
          done: null,
        };

        answering({ ...ALLEN, owner: "Me" }, {}, [ALLEN_CARD]);

        server.use(
          http.post("*/plans", async ({ request }) => {
            sent.push(await request.json());

            return HttpResponse.json({ moves: [move], move: "waiver" });
          }),
          http.delete("*/plans/:move", () => HttpResponse.json({ moves: [], move: "waiver" })),
        );

        const play = yield* opened();

        yield* play.click(HtmlLocator.role("button", { name: "Plan a move with Josh Allen" }));

        yield* play.type(HtmlLocator.label("Day to make the move"), "2027-01-05");

        yield* play.click(HtmlLocator.role("button", { name: "Plan move" }));

        yield* play.expect(HtmlLocator.role("button", { name: "Forget: Drop Josh Allen" })).toExist();

        assert.deepStrictEqual(sent, [
          { day: "2027-01-05", drop_id: ALLEN.player_id, drop_name: ALLEN.name, add_id: "", add_name: "", returning: "" },
        ]);

        yield* play.click(HtmlLocator.role("button", { name: "Forget: Drop Josh Allen" }));

        yield* play.expect(Locator.text("None planned")).toExist();
      }),
    );

    it.effect("offers no plan for a player somebody else holds", () =>
      Effect.gen(function* () {
        answering({ ...ALLEN, owner: "Rival" });

        const play = yield* opened();

        yield* play.expect(drawer).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: "Plan a move with Josh Allen" })).toBeAbsent();
      }),
    );
  });

  it.layer(page(), { buildPerTest: true })("watching", (it) => {
    it.effect("offers no star on a player somebody holds", () =>
      Effect.gen(function* () {
        answering(ALLEN);

        const play = yield* opened();

        yield* play.expect(drawer).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: "Watch for a role opening" })).toBeAbsent();
      }),
    );

    it.effect("stars a player nobody holds on the server, and the star and its name say so", () =>
      Effect.gen(function* () {
        const sent: unknown[] = [];

        answering({ ...ALLEN, available: true });

        server.use(
          http.get("*/watchlist", () => HttpResponse.json({ player_ids: [] })),
          http.post("*/watchlist", async ({ request }) => {
            sent.push(await request.json());

            return HttpResponse.json({ player_ids: [ALLEN.player_id] });
          }),
        );

        const play = yield* opened();

        yield* play.click(HtmlLocator.role("button", { name: "Watch for a role opening" }));

        assert.deepStrictEqual(sent, [{ player_id: ALLEN.player_id, watched: true }]);

        yield* play.expect(HtmlLocator.role("button", { name: "Watching: stop" })).toHaveAttribute("aria-pressed", "true");
      }),
    );
  });
});

/** The facts under his name, each label to its value: the first list in the drawer, its header's. */
function facts(root: { all: (locator: Locator.Locator) => ReadonlyArray<Locator.Node> }): Record<string, string> {
  const terms = root.all(Locator.inside(drawer, Locator.tag("dt"))).map(Locator.textOf);
  const values = root.all(Locator.inside(drawer, Locator.tag("dd"))).map(Locator.textOf);

  return Object.fromEntries(terms.map((term, i) => [term, values[i] ?? ""]));
}
