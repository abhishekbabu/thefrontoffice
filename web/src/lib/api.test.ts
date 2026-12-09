import { describe, expect, it } from "vitest";
import { Effect } from "effect";
import { api, entryOf, failure, isExpired, leagueApi } from "@/lib/api";
import { HttpResponse, type JsonBodyType } from "msw";
import { http, server } from "@/test/server";

describe("reading a failed response", () => {
  it("carries the server's sentence, code and remedy as they are", () => {
    const remedy = { action: "retry", label: "Try again", url: "", platform: "", command: "" } as const;
    const error = failure({ detail: "Sleeper is not responding.", code: "platform_unavailable", remedy }, "503");

    expect([error.message, error.code, error.remedy]).toEqual(["Sleeper is not responding.", "platform_unavailable", remedy]);
  });

  it("says the server did not answer where nothing it sent came back", () => {
    const error = failure(null, "502 Bad Gateway");

    expect(error.code).toBe("error");
    expect(error.message).toContain("502 Bad Gateway");
  });
});

/** The method and path of each request `ask` made, each answered with `body`. */
async function asked(ask: () => Effect.Effect<unknown, unknown>, body: JsonBodyType = []): Promise<string[]> {
  const seen: string[] = [];

  server.use(
    http.all("*", ({ request }) => {
      const url = new URL(request.url);

      seen.push(`${request.method} ${url.pathname}${url.search}`);

      return HttpResponse.json(body);
    }),
  );

  await Effect.runPromise(Effect.ignore(ask()));

  return seen;
}

describe("addressing a league", () => {
  it("names its competition and platform apart, as the entry's key joins them", () => {
    expect([entryOf("nba-yahoo"), entryOf("premier-league-fpl")]).toEqual([
      { competition: "nba", platform: "yahoo" },
      { competition: "premier-league", platform: "fpl" },
    ]);
  });

  it("encodes every segment, so an id with a slash in it stays one segment", async () => {
    expect(await asked(() => leagueApi("nfl-sleeper", "a/b").teamRoster("t 1"))).toEqual([
      "GET /api/competitions/nfl/platforms/sleeper/leagues/a%2Fb/teams/t%201/roster",
    ]);
  });

  it("asks a roster in the order clicked, leaving out what the server defaults, your own as `me`", async () => {
    const league = leagueApi("nfl-sleeper", "1");

    expect(
      await asked(() =>
        Effect.andThen(league.roster({ sort: "Proj", descending: false }), league.roster({ sort: "", descending: true })),
      ),
    ).toEqual([
      "GET /api/competitions/nfl/platforms/sleeper/leagues/1/teams/me/roster?sort=Proj&descending=false",
      "GET /api/competitions/nfl/platforms/sleeper/leagues/1/teams/me/roster?descending=true",
    ]);
  });

  it("marks and clears a player by putting and deleting him, rather than posting a flag", async () => {
    const league = leagueApi("nba-yahoo", "L");

    expect(
      await asked(
        () =>
          Effect.andThen(
            league.markUntouchable({ player_id: "p1", untouchable: true }),
            league.markWatched({ player_id: "p2", watched: false }),
          ),
        { player_ids: [] },
      ),
    ).toEqual([
      "PUT /api/competitions/nba/platforms/yahoo/leagues/L/untouchables/p1",
      "DELETE /api/competitions/nba/platforms/yahoo/leagues/L/watchlist/p2",
    ]);
  });

  it("pins a league at its own address", async () => {
    expect(await asked(() => api.pin({ key: "nfl-sleeper", league_id: "9", pinned: false }), { leagues: [] })).toEqual([
      "DELETE /api/competitions/nfl/platforms/sleeper/leagues/9/pin",
    ]);
  });
});

describe("an answer the contract does not read", () => {
  it("fails as the page reads every failure, rather than handing a component the wrong shape", async () => {
    server.use(http.get("*/teams", () => HttpResponse.json([{ team_id: 7 }])));

    const error = await Effect.runPromise(Effect.flip(leagueApi("nfl-sleeper", "1").teams()));

    expect(error.code).toBe("error");
  });

  it("carries the condition the server named, with its remedy", async () => {
    const remedy = { action: "settings", label: "Open Settings", url: "", platform: "", command: "" };

    server.use(
      http.get("*/week", () =>
        HttpResponse.json({ detail: "Sleeper is not set up.", code: "not_configured", remedy }, { status: 409 }),
      ),
    );

    const error = await Effect.runPromise(Effect.flip(leagueApi("nfl-sleeper", "1").week()));

    expect([error.message, error.code, error.remedy]).toEqual(["Sleeper is not set up.", "not_configured", remedy]);
  });
});

describe("a conversation the server no longer holds", () => {
  it("is told apart by its code, so the page opens a fresh one instead of asking the old id forever", () => {
    expect(isExpired(failure({ detail: "Expired.", code: "chat_expired", remedy: null }, "404"))).toBe(true);
    expect(isExpired(failure({ detail: "No such league.", code: "not_found", remedy: null }, "404"))).toBe(false);
    expect(isExpired(new Error("chat_expired"))).toBe(false);
  });
});
