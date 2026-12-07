import { describe, expect, it } from "@effect/vitest";
import { Option } from "effect";
import { asked, clubOf, NEEDS, type Short, tabsOf } from "@/components/league/players/wire-query";
import { AppRoute } from "@/lib/route";

const choices = { tab: "needs", need: "", sort: null, search: "", position: "", offset: 0 };
const categories: Short = { format: "categories", weak: ["AST", "TO"], fewer_wins: ["TO"] };
const points: Short = { format: "points", weak: ["C"], fewer_wins: [] };

describe("what the table asks for", () => {
  it("opens on the first page ranked by your needs, the same query as the picks", () => {
    expect(asked(choices, categories, [])).toEqual(NEEDS);
  });

  it("ranks by value with the competition's own order", () => {
    expect(asked({ ...choices, tab: "value" }, null, null)?.sort).toBe("");
  });

  it("keeps streamers or keepers, ranked by your needs", () => {
    expect(asked({ ...choices, tab: "keeper" }, null, null)).toMatchObject({ pickup: "keeper", sort: NEEDS.sort });
  });

  it("asks for the starred players by id, and for nothing while nobody is starred", () => {
    expect(asked({ ...choices, tab: "watch" }, null, ["a"])?.ids).toEqual(["a"]);
    expect(asked({ ...choices, tab: "watch" }, null, [])).toBeUndefined();
    expect(asked({ ...choices, tab: "watch" }, null, null)).toBeUndefined();
  });

  it("lists one of the competition's own views", () => {
    expect(asked({ ...choices, tab: "view:Trending" }, null, null)).toMatchObject({ view: "Trending", sort: "" });
  });

  it("ranks by one need alone: more of it first, less where the league wins it by less", () => {
    expect(asked({ ...choices, need: "AST" }, categories, null)).toMatchObject({ sort: "AST", descending: true });
    expect(asked({ ...choices, need: "TO" }, categories, null)).toMatchObject({ sort: "TO", descending: false });
  });

  it("keeps a points league's short position", () => {
    expect(asked({ ...choices, need: "C" }, points, null)).toMatchObject({ position: "C", sort: NEEDS.sort });
  });

  it("ignores a need that is no longer one", () => {
    expect(asked({ ...choices, need: "BLK" }, categories, null)?.sort).toBe(NEEDS.sort);
  });

  it("orders by a clicked column over everything else", () => {
    const sort = { column: "Min", descending: false };

    expect(asked({ ...choices, need: "AST", sort }, categories, null)).toMatchObject({ sort: "Min", descending: false });
  });

  it("keeps the club the address asks for, whatever the tab", () => {
    expect(asked({ ...choices, tab: "value", club: "LAL" }, null, null)).toMatchObject({ club: "LAL", sort: "" });
  });
});

describe("the club asked for", () => {
  it("reads `?club=` off a league page's address, and nothing elsewhere", () => {
    expect(clubOf(Option.getOrThrow(AppRoute.parse("/nba-yahoo/L1/players?club=LAL")))).toBe("LAL");
    expect(clubOf(Option.getOrThrow(AppRoute.parse("/nba-yahoo/L1/players")))).toBe("");
    expect(clubOf(Option.getOrThrow(AppRoute.parse("/settings")))).toBe("");
  });
});

describe("the tabs offered", () => {
  it("offers streamers, keepers and the watchlist only where the wire has them, then its own lists", () => {
    const ids = (page: Parameters<typeof tabsOf>[0]) => tabsOf(page).map((t) => t.id);

    expect(ids(null)).toEqual(["needs", "value"]);

    expect(ids({ players: [{ pickup: "keeper" }], watchable: true, views: ["IR"] })).toEqual([
      "needs",
      "value",
      "streamer",
      "keeper",
      "watch",
      "view:IR",
    ]);
  });
});
