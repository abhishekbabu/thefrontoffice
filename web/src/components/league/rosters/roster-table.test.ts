import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { foldOrder, RosterTable, toOrder } from "@/components/league/rosters/roster-table";
import type { PlayerCard } from "@/lib/types";
import { page, showing } from "@/test/play";
import { cardOf, role } from "@/test/players";

const card = (id: string, without: string, notes: Record<string, string> = {}): PlayerCard => ({
  player_id: id,
  club: "",
  helps: [],
  range: null,
  standing: {},
  this_week: null,
  columns: { Player: id, Without: without },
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
  notes,
  tones: {},
  roles: { Player: "player" },
});

/** The table of `players`, sortable and unsorted, on a page of its own. */
const table = (players: PlayerCard[], hints?: Record<string, string>) =>
  HtmlPlay.make(
    showing((h) => RosterTable(h, { players, empty: { title: "Nobody" }, sort: null, onSort: unsorted, hints })),
    {},
  );

/** A page that holds no sort has no message for one: no test here clicks a heading. */
function unsorted(): never {
  throw new Error("no test sorts this table");
}

const classes = (node: Locator.Node) => (node.attrs?.class ?? "").split(" ");

/** What a screen reader hears of every cell that explains itself on focus: a focusable button carrying its note. */
const noted = (play: Effect.Success<ReturnType<typeof table>>) =>
  play.root
    .all(Locator.inside(Locator.tag("td"), Locator.attr("aria-label")))
    .map((node) => node.attrs?.["aria-label"])
    // Not the note on folded columns, which a laptop shows only where a column folds.
    .filter((label) => !label?.startsWith("More: "));

describe("RosterTable", () => {
  it.layer(page(), { buildPerTest: true })("a roster", (it) => {
    it.effect("says what a column measures on its heading", () =>
      Effect.gen(function* () {
        const hints = { Without: "Points a game with a teammate out" };

        const play = yield* table([card("Mayer", "—")], hints);

        yield* play.expect(HtmlLocator.role("button", { name: /^Points a game with a teammate out\. Sort by Without/ })).toExist();
      }),
    );

    it.effect("dates a row read from a copy past its freshness, and only that row", () =>
      Effect.gen(function* () {
        const held: PlayerCard = { ...card("Held", "—"), as_of: "2026-11-22T18:00:00Z" };

        const play = yield* table([held, card("Fresh", "—")]);

        const dated = play.root.all(Locator.tag("td")).filter((td) => Locator.textOf(td).includes("as of"));

        assert.deepStrictEqual(
          dated.map((td) => Locator.textOf(td).startsWith("Held")),
          [true],
        );
      }),
    );

    it.effect("aligns a column with a role as words, though a number sorts it", () =>
      Effect.gen(function* () {
        const row: PlayerCard = {
          ...card("Barner", "—"),
          columns: { Player: "Barner", Opponent: "vs SF, easiest", Proj: "7.39" },
          values: { Opponent: 1.1, Proj: 7.39 },
          roles: { Player: "player", Opponent: "opponent" },
        };

        const play = yield* table([row]);

        const aligned = play.root
          .all(Locator.tag("td"))
          .filter((td) => classes(td).includes("text-right"))
          .map((td) => Locator.textOf(td));

        assert.deepStrictEqual(aligned, ["7.39"]);
      }),
    );

    it.effect("colors a toned cell by its tone, its text unchanged", () =>
      Effect.gen(function* () {
        const soft: PlayerCard = { ...card("Barner", "—"), tones: { Without: "good" } };

        const play = yield* table([soft, card("Kelce", "—")]);

        const toned = play.root
          .all(Locator.tag("span"))
          .filter((span) => classes(span).includes("text-ok"))
          .map((span) => Locator.textOf(span));

        assert.deepStrictEqual(toned, ["—"]);
      }),
    );

    it.effect("gives an abbreviated cell its full reading, reachable by keyboard, and leaves the rest plain", () =>
      Effect.gen(function* () {
        const note = "Without Brock Bowers (TE, Q): 6.10/game in 3 games · 8.60 with";

        const play = yield* table([card("Mayer", "Bowers Q", { Without: note }), card("Kelce", "—")]);

        assert.deepStrictEqual(noted(play), [`Bowers Q: ${note}`]);

        yield* play.expect(HtmlLocator.role("button", { name: `Bowers Q: ${note}` })).toExist();

        assert.include(play.root.text(), "—");
      }),
    );

    it.effect("puts whose absence a player's role hangs on beside his name, its figures on focus", () =>
      Effect.gen(function* () {
        const leaning: PlayerCard = { ...card("Mayer", "—"), dependence: role("boosted") };

        const play = yield* table([leaning, card("Kelce", "—")]);

        yield* play
          .expect(HtmlLocator.role("button", { name: /^boost → 12 Dec\. Boosted: Bowers out, back ~12 Dec\. Without Brock Bowers/ }))
          .toExist();

        assert.lengthOf(noted(play), 1);
      }),
    );

    it.effect("gives a status badge its fuller reading, and leaves one without a note a plain badge", () =>
      Effect.gen(function* () {
        const status = (id: string, value: string, notes: Record<string, string> = {}): PlayerCard => ({
          ...card(id, "—", notes),
          columns: { Player: id, Status: value },
          roles: { Player: "player", Status: "status" },
        });

        const play = yield* table([status("Curry", "O", { Status: "back ~22 Nov" }), status("Butler", "GTD")]);

        assert.deepStrictEqual(noted(play), ["O: back ~22 Nov"]);

        assert.include(play.root.text(), "GTD");
      }),
    );

    it.effect("on a roster, moves his return day and role into the status cell and chips a drop", () =>
      Effect.gen(function* () {
        const back = { day: "2027-01-02", firm: true, source: "ESPN", status: "Out", word: "", as_of: null, url: "" };

        const row: PlayerCard = {
          ...card("Chet", "—"),
          columns: { Player: "Chet", Status: "O", Trade: "" },
          roles: { Player: "player", Status: "status", Trade: "market" },
          expected_return: back,
          dependence: role("boosted"),
        };

        const drops = new Set(["Chet"]);

        const play = yield* HtmlPlay.make(
          showing((h) =>
            RosterTable(h, { players: [row], empty: { title: "Nobody" }, sort: null, onSort: unsorted, roster: { drops } }),
          ),
          {},
        );

        const cells = play.root.all(Locator.tag("td")).map((td) => Locator.textOf(td));

        assert.notInclude(cells[0], "12 Dec");

        assert.include(cells[1], "2 Jan");

        assert.include(cells[1], "12 Dec");

        assert.include(cells[2], "Drop");
      }),
    );
  });
});

describe("toOrder", () => {
  it("asks for no column where none is sorted, so the competition's own order is one entry", () => {
    assert.deepStrictEqual(toOrder(null), {});

    assert.deepStrictEqual(toOrder({ column: "Proj", descending: false }), { sort: "Proj", descending: false });
  });
});

describe("which columns fold on a laptop", () => {
  it("folds the words that describe him, from the right, and never his name, a figure, a status or a call", () => {
    const row = cardOf("1", {
      columns: { Player: "Shai", Pos: "PG", Team: "OKC", Slot: "Util", PTS: "32.8", Status: "GTD", Playoffs: "11 g", Trade: "Sell high" },
      values: { PTS: 32.8 },
      roles: { Player: "player", Slot: "slot", Status: "status", Trade: "market" },
    });

    assert.deepStrictEqual(foldOrder(row, new Set(["PTS"])), { Playoffs: 1, Slot: 2, Team: 3, Pos: 4 });
  });
});
