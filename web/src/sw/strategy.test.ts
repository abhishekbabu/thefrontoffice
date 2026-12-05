import { describe, expect, it } from "vitest";
import { strategyFor } from "@/sw/strategy";

const ORIGIN = "https://office.example";

const asked = (path: string, { method = "GET", mode = "cors", origin = ORIGIN } = {}) =>
  strategyFor({ method, mode, url: `${origin}${path}` }, ORIGIN);

describe("what the service worker answers", () => {
  it("leaves every API request to the network, so no user data is kept", () => {
    expect(asked("/api/competitions")).toBe("network");

    expect(asked("/api/competitions/nba-yahoo/leagues/L1/week", { mode: "navigate" })).toBe("network");
  });

  it("leaves writes and other origins to the network", () => {
    expect(asked("/assets/index-abc.js", { method: "POST" })).toBe("network");

    expect(asked("/css2", { origin: "https://fonts.googleapis.com" })).toBe("network");
  });

  it("answers any address the app owns with the page, and its hashed files from what it kept", () => {
    expect(asked("/nfl-sleeper/L1/activity", { mode: "navigate" })).toBe("page");

    expect(asked("/assets/index-abc.js")).toBe("asset");

    expect(asked("/icons/icon-192.png")).toBe("static");
  });
});
