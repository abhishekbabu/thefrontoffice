import { HtmlLocator, HtmlPlay } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { HttpResponse } from "msw";
import { LeagueSwitcher } from "@/components/league/switcher/switcher";
import type { Inbox } from "@/lib/queries/inbox";
import type { League } from "@/lib/types";
import { competitionOf } from "@/test/leagues";
import { page } from "@/test/play";
import { http, server } from "@/test/server";

const NBA = competitionOf({ key: "nba-yahoo", label: "NBA (Yahoo)", finds_trades: true });
const FPL = competitionOf({ key: "premier-league-fpl", label: "FPL" });
const BLOCKED = competitionOf({ key: "nfl-sleeper", label: "NFL", blocked: { detail: "Down.", code: "platform_unavailable", remedy: null } });

const GM3: League = { league_id: "1", name: "GM 3", detail: "private", url: "", public: false };
const OTHER: League = { league_id: "2", name: "High Score", detail: "public", url: "", public: true };
const HOOD: League = { league_id: "9", name: "Hood h2h", detail: "1st · head-to-head", url: "", public: false };

type Status = Inbox["leagues"][number];

const status = (over: Partial<Status> & Pick<Status, "league_id" | "league">): Status => ({
  key: "nba-yahoo",
  record: "",
  win: null,
  detail: "",
  url: "",
  public: false,
  pinned: false,
  window: "",
  opponent: "",
  race: "",
  budget: [],
  stream: null,
  ...over,
});

const INBOX: Inbox = {
  items: [],
  leagues: [
    status({ league_id: "1", league: "GM 3", record: "7-5", win: 0.12 }),
    status({ league_id: "2", league: "High Score", win: 0.98 }),
  ],
  failures: [],
};

const opened = Effect.gen(function* () {
  server.use(
    http.get("*/api/competitions", () => HttpResponse.json([NBA, FPL, BLOCKED])),
    http.get("*/api/competitions/nba/platforms/yahoo/leagues", () => HttpResponse.json([GM3, OTHER])),
    http.get("*/api/competitions/premier-league/platforms/fpl/leagues", () => HttpResponse.json([HOOD])),
    http.get("*/api/inbox", () => HttpResponse.json(INBOX)),
  );

  const play = yield* HtmlPlay.make(LeagueSwitcher, { competition: NBA, league: GM3 });

  yield* play.click(HtmlLocator.role("button", { name: "GM 3: switch league" }));

  return play;
});

const link = (name: RegExp) => HtmlLocator.role("link", { name });

describe("the league switcher", () => {
  it.layer(page("/nba-yahoo/1"), { buildPerTest: true })("open", (it) => {
    it.effect("lists every playable league across competitions, each linked to its Today", () =>
      Effect.gen(function* () {
        const play = yield* opened;

        yield* play.expect(link(/High Score/)).toHaveAttribute("href", "/nba-yahoo/2");

        yield* play.expect(link(/Hood h2h/)).toHaveAttribute("href", "/premier-league-fpl/9");

        yield* play.expect(Locator.text("NFL")).toBeAbsent();
      }),
    );

    it.effect("marks the league on screen", () =>
      Effect.gen(function* () {
        const play = yield* opened;

        yield* play.expect(link(/GM 3/)).toHaveAttribute("aria-current", "page");

        yield* play.expect(Locator.attr("aria-current", "page")).toHaveCount(1);
      }),
    );

    it.effect("says where you stand in each: record and win chance, else the league's own line", () =>
      Effect.gen(function* () {
        const play = yield* opened;

        yield* play.expect(Locator.inside(link(/GM 3/), Locator.text("7-5 · 12% to win"))).toExist();

        yield* play.expect(Locator.inside(link(/High Score/), Locator.text("98% to win"))).toExist();

        yield* play.expect(Locator.inside(link(/Hood h2h/), Locator.text("1st · head-to-head"))).toExist();
      }),
    );

    it.effect("leads back to every league and to Settings", () =>
      Effect.gen(function* () {
        const play = yield* opened;

        yield* play.expect(link(/All leagues/)).toHaveAttribute("href", "/");

        yield* play.expect(link(/Settings/)).toHaveAttribute("href", "/settings");
      }),
    );

    it.effect("offers the mode away from the one painted, there being no rail on a phone's league page", () =>
      Effect.gen(function* () {
        const play = yield* opened;
        const light = !document.documentElement.classList.contains("dark");

        yield* play.expect(HtmlLocator.role("button", { name: light ? "Dark" : "Light" })).toExist();
      }),
    );
  });

  it.layer(page("/nba-yahoo/1/roster"), { buildPerTest: true })("open on a page other than Today", (it) => {
    it.effect("keeps the page in each league it links to", () =>
      Effect.gen(function* () {
        const play = yield* opened;

        yield* play.expect(link(/High Score/)).toHaveAttribute("href", "/nba-yahoo/2/roster");

        yield* play.expect(link(/Hood h2h/)).toHaveAttribute("href", "/premier-league-fpl/9/roster");
      }),
    );
  });

  it.layer(page("/nba-yahoo/1/trades"), { buildPerTest: true })("open on a page another league lacks", (it) => {
    it.effect("opens Today in a league that does not offer it", () =>
      Effect.gen(function* () {
        const play = yield* opened;

        yield* play.expect(link(/High Score/)).toHaveAttribute("href", "/nba-yahoo/2/trades");

        yield* play.expect(link(/Hood h2h/)).toHaveAttribute("href", "/premier-league-fpl/9");
      }),
    );
  });
});
