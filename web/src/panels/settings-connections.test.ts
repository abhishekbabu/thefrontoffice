import { assert, describe, it } from "@effect/vitest";
import type { CaptureStatus, Setting, SettingsGroup } from "@/lib/types";
import { competitionOf } from "@/test/leagues";
import { connections, leagues } from "@/panels/settings-connections";

function key(name: string, unlocks: string, present: boolean): Setting {
  return {
    key: name,
    field: name.toLowerCase(),
    secret: true,
    present,
    kind: "text",
    choices: [],
    value: "",
    shadowed: false,
    effective: "",
    mode: "",
    hint: "",
    unlocks,
  };
}

function group(title: string, section: SettingsGroup["section"], platform: string, settings: Setting[] = [], syncs = false): SettingsGroup {
  return { title, note: "", section, platform, syncs, switch: "", modes: {}, writable: true, settings };
}

const SESSION: CaptureStatus = {
  active: false,
  synced_at: null,
  leagues: ["GM 3", "Other"],
  session: { expired: true, fetched_at: null },
  renews: true,
  mode: "session",
  methods: [
    { mode: "session", title: "Session cookie", problem: "", note: "", renew: "Refresh from Ardia", bookmark: "", lead: "", steps: [], unfinished: true },
  ],
};

describe("each connection's status line", () => {
  it("says how a browser-synced platform is going, with the control that renews its session", () => {
    const [yahoo] = connections([group("NBA on Yahoo", "platforms", "yahoo", [], true)], SESSION, []);

    assert.include(yahoo?.text, "NBA on Yahoo · session");

    assert.strictEqual(yahoo?.status, "Fix");

    assert.strictEqual(yahoo?.renew, "Refresh from Ardia");
  });

  it("calls a platform connected once a competition it carries has its credentials, else offers to set it up", () => {
    const groups = [group("NFL on Sleeper", "platforms", "sleeper"), group("FPL", "platforms", "fpl")];
    const competitions = [competitionOf({ key: "nfl-sleeper", platform: "sleeper", configured: true })];

    const [sleeper, fpl] = connections(groups, null, competitions);

    assert.deepStrictEqual([sleeper?.status, sleeper?.unset], ["OK", false]);

    assert.deepStrictEqual([fpl?.status, fpl?.unset], ["Off", true]);
  });

  it("counts the leagues of a connected platform's competitions, and of no other line", () => {
    const groups = [group("NFL on Sleeper", "platforms", "sleeper"), group("FPL", "platforms", "fpl"), group("AI", "ai", "")];
    const competitions = [competitionOf({ key: "nfl-sleeper", platform: "sleeper", configured: true })];

    const counted = connections(groups, null, competitions).map((line) => line.counted);

    assert.deepStrictEqual(counted, [["nfl-sleeper"], [], []]);

    assert.deepStrictEqual([leagues(1), leagues(5)], ["1 league", "5 leagues"]);
  });

  it("leaves a browser-synced platform's count to its sync", () => {
    const [yahoo] = connections([group("NBA on Yahoo", "platforms", "yahoo", [], true)], SESSION, []);

    assert.deepStrictEqual(yahoo?.counted, []);
  });

  it("names the model providers set, in the order each backs up the last, on one line", () => {
    const ai = group("Model providers", "ai", "", [
      key("GOOGLE_API_KEY", "Gemini", false),
      key("GROQ_API_KEY", "Groq", true),
      key("OPENROUTER_API_KEY", "OpenRouter", true),
    ]);

    const [line] = connections([ai], null, []);

    assert.strictEqual(line?.text, "AI · Groq, then OpenRouter");

    assert.strictEqual(line?.unset, false);
  });
});
