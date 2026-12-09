import { HtmlLocator, HtmlPlay, HtmlScene } from "@effect/ui/html/testing";
import { Locator } from "@effect/ui/testing";
import { assert, describe, it } from "@effect/vitest";
import { Effect } from "effect";
import { HttpResponse } from "msw";
import type { CaptureStatus, Setting, SettingsGroup } from "@/lib/types";
import { SettingsEvents, SettingsPanel } from "@/panels/Settings";
import { SetBookmark } from "@/panels/settings-sync";
import { competitionOf, leagueOf } from "@/test/leagues";
import { page } from "@/test/play";
import { http, server } from "@/test/server";

const group = (title: string, section: SettingsGroup["section"], platform = "", settings: Setting[] = []): SettingsGroup => ({
  title,
  note: "",
  section,
  platform,
  // Every platform group here is one read from a browser sync.
  syncs: platform !== "",
  switch: "",
  modes: {},
  writable: true,
  settings,
});

const YAHOO = group("NBA on Yahoo", "platforms", "yahoo");
const YAHOO_CARD = HtmlLocator.role("group", { name: "NBA on Yahoo" });

type Play = HtmlPlay.HtmlPlay<unknown, unknown, unknown, unknown>;

/** Every element of `locator` on the page, as text. */
const texts = (play: { root: { all: Play["root"]["all"] } }, locator: Locator.Locator) =>
  play.root.all(locator).map((node) => Locator.textOf(node));

/** How reading a platform is going, without the ways to read it, which `described` adds. */
type Reading = Omit<CaptureStatus, "mode" | "methods">;

type SyncMethod = CaptureStatus["methods"][number];

const method = (mode: string, title: string, setup: Partial<SyncMethod> = {}): SyncMethod => ({
  mode,
  title,
  problem: "",
  note: "",
  renew: "",
  bookmark: "",
  lead: "",
  steps: [],
  unfinished: false,
  ...setup,
});

/** `status`, with each way Yahoo is read set up as the server describes it. */
const described = (status: Reading): CaptureStatus => ({
  ...status,
  mode: status.active ? "browser" : status.session ? "session" : "oauth",
  methods: [
    method("oauth", "OAuth"),
    method("session", "Session cookie", {
      problem: status.session?.expired ? "Yahoo refused the cookie." : "",
      renew: status.renews ? "Refresh from Ardia" : "",
      steps: ["Pick a request to `pub-api-ro.fantasysports.yahoo.com`.", "Paste it into YAHOO_SESSION_COOKIE above."],
    }),
    method("browser", "Sync bookmark", { bookmark: "Sync Yahoo", steps: ["Drag the button to your bookmarks bar."] }),
  ],
});

/** Settings showing `groups`, with Yahoo's reading `status`. */
const settingsWith = (status: Reading, groups: SettingsGroup[] = [YAHOO]) =>
  Effect.gen(function* () {
    server.use(
      http.get("*/api/settings", () => HttpResponse.json(groups)),
      http.get("*/api/platforms/yahoo/capture", () => HttpResponse.json(described(status))),
      http.get("*/api/competitions", () => HttpResponse.json([])),
    );

    const play = yield* HtmlPlay.make(SettingsPanel, {});

    return { play, card: texts(play, YAHOO_CARD).join("") };
  });

const NEVER_SYNCED: Reading = { active: true, synced_at: null, leagues: [], session: null, renews: false };

describe("Yahoo status", () => {
  it.layer(page(), { buildPerTest: true })("in the Yahoo card", (it) => {
    it.effect("is not shown without a Yahoo group", () =>
      Effect.gen(function* () {
        const { play } = yield* settingsWith(NEVER_SYNCED, []);

        assert.notInclude(play.root.text(), "Sync Yahoo");
      }),
    );

    it.effect("says it has never run before the first sync", () =>
      Effect.gen(function* () {
        const { card } = yield* settingsWith(NEVER_SYNCED);

        assert.include(card, "Never synced");
      }),
    );

    it.effect("says when it last ran, and how many leagues it holds, in its status", () =>
      Effect.gen(function* () {
        const synced = new Date();

        synced.setHours(9, 5);

        const { card } = yield* settingsWith({
          active: true,
          synced_at: synced.toISOString(),
          leagues: ["Hoops", "Dunks"],
          session: null,
          renews: false,
        });

        assert.match(card, /2 leagues · last synced 0?9:05/);

        assert.notInclude(card, "Hoops");
      }),
    );

    it.effect("says how to copy the session cookie, and where it goes, while read with one", () =>
      Effect.gen(function* () {
        const { card } = yield* settingsWith({
          active: false,
          synced_at: null,
          leagues: [],
          session: { fetched_at: null, expired: false },
          renews: false,
        });

        assert.include(card, "pub-api-ro.fantasysports.yahoo.com");

        assert.include(card, "YAHOO_SESSION_COOKIE");
      }),
    );

    it.effect("read with the session, says when it last fetched", () =>
      Effect.gen(function* () {
        const fetched = new Date();

        fetched.setHours(9, 5);

        const { card } = yield* settingsWith({
          active: false,
          synced_at: null,
          leagues: [],
          session: { fetched_at: fetched.toISOString(), expired: false },
          renews: false,
        });

        assert.match(card, /Last fetched 0?9:05/);
      }),
    );

    it.effect("read with the session, says it expired in words", () =>
      Effect.gen(function* () {
        const { card } = yield* settingsWith({
          active: false,
          synced_at: null,
          leagues: [],
          session: { fetched_at: null, expired: true },
          renews: false,
        });

        assert.include(card, "Session expired");
      }),
    );

    it.effect("offers taking the cookie from Ardia where the server can read it, and asks for it on a click", () =>
      Effect.gen(function* () {
        let renewed = 0;

        server.use(
          http.post("*/api/platforms/yahoo/session", () => {
            renewed += 1;

            return HttpResponse.json({ cookies: 2, changed: true });
          }),
        );

        const { play } = yield* settingsWith({
          active: false,
          synced_at: null,
          leagues: [],
          session: { fetched_at: null, expired: true },
          renews: true,
        });

        yield* play.click(Locator.inside(YAHOO_CARD, HtmlLocator.role("button", { name: "Refresh from Ardia" })));

        assert.strictEqual(renewed, 1);
      }),
    );

    it.effect("offers no Ardia button where the server cannot read it", () =>
      Effect.gen(function* () {
        const { play } = yield* settingsWith({
          active: false,
          synced_at: null,
          leagues: [],
          session: { fetched_at: null, expired: true },
          renews: false,
        });

        yield* play.expect(Locator.inside(YAHOO_CARD, HtmlLocator.role("button", { name: "Refresh from Ardia" }))).toBeAbsent();
      }),
    );
  });

  // The bookmark's `javascript:` link is set on the element by a mount, which
  // no test host runs: a scene says what the mount is given.
  it.effect("offers the bookmark, built to call back the app it is served from", () =>
    Effect.gen(function* () {
      const s = yield* HtmlScene.make(SettingsPanel, {});

      s.loaded("settings", [YAHOO]).loaded("competitions", []).loaded("capture", described(NEVER_SYNCED)).expectMount(SetBookmark({ app: window.location.origin }));

      assert.isNotNull(s.query(HtmlLocator.role("link", { name: "Sync Yahoo" })));
    }).pipe(Effect.scoped),
  );
});

function setting(key: string, kind: Setting["kind"], value: string, choices: string[] = [], mode = ""): Setting {
  return {
    key,
    field: key.toLowerCase(),
    secret: false,
    present: true,
    kind,
    choices,
    value,
    shadowed: false,
    effective: value,
    mode,
    hint: "",
    unlocks: "",
  };
}

const GROUPS: SettingsGroup[] = [
  group("NBA on Yahoo", "platforms", "yahoo", [
    setting("YAHOO_SOURCE", "choice", "oauth", ["oauth", "browser", "session"]),
    setting("LOG_LEVEL", "choice", "INFO", ["DEBUG", "INFO", "WARNING"]),
    setting("DEBUG_MODE", "boolean", "false"),
  ]),
];

/** Settings with the fixed-value fields, and every PUT the page sends recorded. */
const fixedValues = Effect.gen(function* () {
  const saved: Record<string, string>[] = [];
  const capture = described({ active: false, synced_at: null, leagues: [], session: null, renews: false });

  server.use(
    http.get("*/api/settings", () => HttpResponse.json(GROUPS)),
    http.get("*/api/platforms/yahoo/capture", () => HttpResponse.json(capture)),
    http.get("*/api/competitions", () => HttpResponse.json([])),
    http.patch("*/api/settings", async ({ request }) => {
      // SAFETY: the settings page PUTs `{ values }`, which the assertions on `saved` read back.
      saved.push(((await request.json()) as { values: Record<string, string> }).values);

      return HttpResponse.json(GROUPS);
    }),
  );

  const play = yield* HtmlPlay.make(SettingsPanel, {});

  const chips = (key: string) => texts(play, Locator.inside(HtmlLocator.role("group", { name: key }), HtmlLocator.role("button")));

  const pressed = (key: string) =>
    texts(play, Locator.inside(HtmlLocator.role("group", { name: key }), Locator.attr("aria-pressed", "true")));

  const chip = (key: string, text: string) =>
    play.click(Locator.inside(HtmlLocator.role("group", { name: key }), HtmlLocator.role("button", { name: text })));

  return {
    play,
    saved,
    chips,
    pressed,
    chip,
    save: HtmlLocator.role("button", { name: /^Save/ }),
    discard: HtmlLocator.role("button", { name: /^Discard/ }),
    status: HtmlLocator.role("status"),
  };
});

describe("Fixed-value settings", () => {
  it.layer(page(), { buildPerTest: true })("chips", (it) => {
    it.effect("offers each choice as a chip, with the stored one pressed", () =>
      Effect.gen(function* () {
        const { chips, pressed } = yield* fixedValues;

        assert.deepStrictEqual(chips("LOG_LEVEL"), ["DEBUG", "INFO", "WARNING"]);

        assert.deepStrictEqual(pressed("LOG_LEVEL"), ["INFO"]);

        assert.deepStrictEqual(pressed("YAHOO_SOURCE"), ["oauth"]);

        assert.lengthOf(chips("DEBUG_MODE"), 2);
      }),
    );

    it.effect("saves the pressed choice, and a boolean as .env spells it", () =>
      Effect.gen(function* () {
        const { play, saved, pressed, chip, save } = yield* fixedValues;

        yield* chip("YAHOO_SOURCE", "browser");

        yield* chip("DEBUG_MODE", "On");

        assert.deepStrictEqual(pressed("YAHOO_SOURCE"), ["browser"]);

        yield* play.click(save);

        assert.deepStrictEqual(saved, [{ YAHOO_SOURCE: "browser", DEBUG_MODE: "true" }]);
      }),
    );

    it.effect("has nothing to save once a choice is pressed back to the stored one", () =>
      Effect.gen(function* () {
        const { play, chip, save } = yield* fixedValues;

        yield* chip("LOG_LEVEL", "DEBUG");

        yield* play.expect(save).toHaveAttribute("disabled", false);

        yield* chip("LOG_LEVEL", "INFO");

        yield* play.expect(save).toBeAbsent();
      }),
    );
  });
});

describe("Saving", () => {
  it.layer(page(), { buildPerTest: true })("the header", (it) => {
    it.effect("says how many changes wait, and that they were saved", () =>
      Effect.gen(function* () {
        const { play, chip, save, status } = yield* fixedValues;

        yield* chip("LOG_LEVEL", "DEBUG");

        yield* play.expect(status).toHaveText("1 unsaved");

        yield* play.click(save);

        yield* play.expect(status).toHaveText("Saved");
      }),
    );

    it.effect("discards every unsaved change at once", () =>
      Effect.gen(function* () {
        const { play, chip, discard, pressed, saved, status } = yield* fixedValues;

        yield* chip("LOG_LEVEL", "DEBUG");

        yield* chip("YAHOO_SOURCE", "session");

        yield* play.click(discard);

        assert.deepStrictEqual(pressed("LOG_LEVEL"), ["INFO"]);

        assert.deepStrictEqual(pressed("YAHOO_SOURCE"), ["oauth"]);

        yield* play.expect(status).toHaveText("");

        yield* play.expect(discard).toBeAbsent();

        assert.deepStrictEqual(saved, []);
      }),
    );

    it.effect("offers no save where .env cannot be written, and says it is read-only", () =>
      Effect.gen(function* () {
        const readOnly = GROUPS.map((each) => ({ ...each, writable: false }));

        server.use(
          http.get("*/api/settings", () => HttpResponse.json(readOnly)),
          http.get("*/api/platforms/yahoo/capture", () => HttpResponse.json(described(NEVER_SYNCED))),
          http.get("*/api/competitions", () => HttpResponse.json([])),
        );

        const play = yield* HtmlPlay.make(SettingsPanel, {});

        yield* play.expect(HtmlLocator.role("group", { name: "LOG_LEVEL" })).toExist();

        yield* play.expect(HtmlLocator.role("button", { name: /^(Save|Nothing to save)/ })).toBeAbsent();

        assert.include(play.root.text(), "Read-only");
      }),
    );

    it.effect("asks to go back from its back button", () =>
      Effect.gen(function* () {
        const { play } = yield* fixedValues;

        yield* play.click(HtmlLocator.role("button", { name: "Back" }));

        assert.deepStrictEqual(play.root.emitted, [SettingsEvents.RequestedBack()]);
      }),
    );
  });
});

describe("Connections", () => {
  it.layer(page(), { buildPerTest: true })("league counts", (it) => {
    it.effect("counts a platform's leagues from the list the league switcher reads", () =>
      Effect.gen(function* () {
        server.use(
          // Read through its API, not a browser sync.
          http.get("*/api/settings", () => HttpResponse.json([{ ...group("NFL on Sleeper", "platforms", "sleeper"), syncs: false }])),
          http.get("*/api/competitions", () =>
            HttpResponse.json([competitionOf({ key: "nfl-sleeper", platform: "sleeper", configured: true })]),
          ),
          http.get("*/api/competitions/nfl/platforms/sleeper/leagues", () => HttpResponse.json([leagueOf("1"), leagueOf("2")])),
        );

        const play = yield* HtmlPlay.make(SettingsPanel, {});

        yield* play.expect(Locator.text("NFL on Sleeper · connected · 2 leagues")).toExist();
      }),
    );
  });
});

describe("Layout", () => {
  it.layer(page(), { buildPerTest: true })("sections", (it) => {
    it.effect("opens on whether each connection is healthy, with every key under Advanced and no untouchables", () =>
      Effect.gen(function* () {
        const { play } = yield* settingsWith({ active: false, synced_at: null, leagues: [], session: null, renews: false }, [
          YAHOO,
          group("Model providers", "ai"),
          group("Tracing", "advanced"),
        ]);

        assert.deepStrictEqual(texts(play, HtmlLocator.role("heading", { level: 2 })), [
          "Connections",
          "Appearance",
          "Platforms",
          "AI",
          "Advanced",
        ]);
      }),
    );
  });
});

describe("Any platform read from the browser", () => {
  it.layer(page(), { buildPerTest: true })("set up in the server's words", (it) => {
    it.effect("shows another platform's way in use, its problem and its steps, with its code set apart", () =>
      Effect.gen(function* () {
        const OTHER = group("Other league", "platforms", "other");

        server.use(
          http.get("*/api/settings", () => HttpResponse.json([OTHER])),
          http.get("*/api/platforms/other/capture", () =>
            HttpResponse.json({
              active: false,
              synced_at: null,
              leagues: [],
              session: null,
              renews: false,
              mode: "token",
              methods: [
                method("token", "Access token", { problem: "Token refused.", steps: ["Copy `abc` from the page."], unfinished: true }),
                method("api", "Public API"),
              ],
            } satisfies CaptureStatus),
          ),
          http.get("*/api/competitions", () => HttpResponse.json([])),
        );

        const play = yield* HtmlPlay.make(SettingsPanel, {});

        const card = HtmlLocator.role("group", { name: "Other league" });

        assert.include(texts(play, card).join(""), "Token refused.");

        assert.deepStrictEqual(texts(play, Locator.inside(card, Locator.tag("code"))), ["abc"]);

        assert.include(texts(play, Locator.inside(card, Locator.tag("summary"))), "Access token");

        // A way with nothing to set up has no steps to fold away.
        assert.notInclude(texts(play, Locator.inside(card, Locator.tag("summary"))), "Public API");
      }),
    );

    it.effect("says which way is in use where nothing is fetched or synced", () =>
      Effect.gen(function* () {
        const { card } = yield* settingsWith({ active: false, synced_at: null, leagues: [], session: null, renews: false });

        assert.include(card, "Reading OAuth");
      }),
    );
  });
});

describe("A group read more than one way", () => {
  const SWITCHED: SettingsGroup = {
    ...group("NBA on Yahoo", "platforms", "yahoo", [
      setting("YAHOO_SOURCE", "choice", "session", ["oauth", "browser", "session"]),
      setting("YAHOO_SESSION_COOKIE", "text", "", [], "session"),
      setting("YAHOO_CLIENT_ID", "text", "", [], "oauth"),
      { ...setting("YAHOO_MAX_WEEKLY_ADDS", "integer", "3"), hint: "fallback only" },
    ]),
    switch: "YAHOO_SOURCE",
    modes: { oauth: "needs a developer app", browser: "run the bookmark", session: "reads your cookie" },
  };

  const session: Reading = { active: false, synced_at: null, leagues: [], session: { fetched_at: null, expired: false }, renews: false };

  const switched = Effect.gen(function* () {
    const { play } = yield* settingsWith(session, [SWITCHED]);

    const card = () => play.root.all(YAHOO_CARD)[0] ?? {};

    const other = () =>
      Locator.all(card(), Locator.tag("details")).find((details) => Locator.textOf(details).startsWith("Other methods"));

    const keys = (root: Locator.Node | undefined) =>
      root === undefined ? [] : Locator.all(root, Locator.tag("code")).map((code) => Locator.textOf(code));

    // Spelled out in the card, rather than folded under "Other methods".
    const shown = (key: string) =>
      keys(card()).filter((text) => text === key).length > keys(other()).filter((text) => text === key).length;

    return { play, card: () => Locator.textOf(card()), other: () => keys(other()), shown };
  });

  it.layer(page(), { buildPerTest: true })("the way chosen", (it) => {
    it.effect("spells out only the way chosen, and folds the others' fields away", () =>
      Effect.gen(function* () {
        const { card, other, shown } = yield* switched;

        assert.include(card(), "reads your cookie");

        assert.notInclude(card(), "needs a developer app");

        assert.isTrue(shown("YAHOO_SESSION_COOKIE"));

        assert.isFalse(shown("YAHOO_CLIENT_ID"));

        assert.include(other(), "YAHOO_CLIENT_ID");
      }),
    );

    it.effect("shows what a way needs as soon as it is pressed, before it is saved", () =>
      Effect.gen(function* () {
        const { play, card, other, shown } = yield* switched;

        yield* play.click(Locator.inside(HtmlLocator.role("group", { name: "YAHOO_SOURCE" }), HtmlLocator.role("button", { name: "oauth" })));

        assert.include(card(), "needs a developer app");

        assert.isTrue(shown("YAHOO_CLIENT_ID"));

        assert.include(other(), "YAHOO_SESSION_COOKIE");
      }),
    );

    it.effect("says what a setting does where it carries a hint", () =>
      Effect.gen(function* () {
        const { card } = yield* switched;

        assert.include(card(), "fallback only");
      }),
    );
  });
});
