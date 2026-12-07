import { devices, type Page } from "@playwright/test";
import { expect, test } from "./suite";
import { serveApi } from "./api";

const { defaultBrowserType: _, ...iPhone } = devices["iPhone 13"];

test.use(iPhone);

/** How far the page, or its scrolling column, runs past the screen's width; 0 when it fits. */
const overflow = (page: Page) =>
  page.evaluate(() => {
    const root = document.documentElement;
    const main = document.querySelector("main");

    return Math.max(root.scrollWidth - root.clientWidth, main ? main.scrollWidth - main.clientWidth : 0);
  });

/**
 * The controls in `scope` a finger cannot reliably hit: under 44px either way. A control's
 * target is its box together with an absolutely placed `::after` drawn to take the tap,
 * whether a margin around it or a whole card it stretches over.
 * A `Hint` is text that explains itself, not a control, and is exempt as inline text is.
 */
const smallTargets = (page: Page, scope: string) =>
  page.evaluate((selector) => {
    const small: string[] = [];
    const controls = `:is(a[href], button, input, select, textarea, summary, [role="tab"], [role="switch"], [tabindex="0"]):not([data-hint])`;

    for (const element of document.querySelectorAll(`${selector} ${controls}`)) {
      if (!(element instanceof HTMLElement)) continue;

      const box = element.getBoundingClientRect();

      if (box.width === 0) continue;

      // Folded inside a closed <details> it is not on screen to tap; its summary is.
      const shut = element.closest("details:not([open])");

      if (shut && element.parentElement !== shut) continue;

      const after = getComputedStyle(element, "::after");
      const holder = getComputedStyle(element).position === "static" ? element.offsetParent : element;
      const inset = { top: parseFloat(after.top), right: parseFloat(after.right), bottom: parseFloat(after.bottom), left: parseFloat(after.left) };
      const stretched = after.position === "absolute" && holder !== null && !Object.values(inset).some(Number.isNaN);
      const at = stretched ? holder.getBoundingClientRect() : box;

      // The `::after`'s own box: its positioned holder's, moved in (or, negative, out) by its insets.
      const drawn = stretched
        ? { top: at.top + inset.top, right: at.right - inset.right, bottom: at.bottom - inset.bottom, left: at.left + inset.left }
        : box;

      // Rounded: a 44px row laid out on fractional pixels measures a hair under.
      const width = Math.round(Math.max(box.right, drawn.right) - Math.min(box.left, drawn.left));
      const height = Math.round(Math.max(box.bottom, drawn.bottom) - Math.min(box.top, drawn.top));

      if (width < 44 || height < 44) small.push(`${element.textContent?.trim() || element.getAttribute("aria-label")}: ${width}x${height}`);
    }

    return small;
  }, scope);

/** Each page, by what shows once its data is in: the inbox on the landing page, a to-do item on the matchup. */
const PAGES = {
  "/": "Pick up Wide Nine",
  "/settings": "Settings",
  "/nfl-sleeper/L1": "Pick up Wide Nine",
  "/nfl-sleeper/L1/schedule": "Nov 30",
  "/nfl-sleeper/L1/fixtures": "Star QB",
  "/nfl-sleeper/L1/roster": "Wide Eight",
  "/nfl-sleeper/L1/trades": "Bad RB",
  "/nfl-sleeper/L1/players": "For your needs",
  "/nfl-sleeper/L1/activity": "Rival ↔ Me",
  "/nfl-sleeper/L1/standings": "1,312.6",
  "/nfl-sleeper/L1/compare": "Coby White",
};

for (const [path, shown] of Object.entries(PAGES))
  test(`${path} fits a phone's width, every control full size`, async ({ page }) => {
    await serveApi(page);

    await page.addInitScript(() => window.localStorage.setItem("compare:nfl-sleeper:L1", JSON.stringify(["p.1", "p.2"])));

    await page.goto(path);

    await expect(page.locator("main").getByText(shown).first()).toBeVisible();

    expect(await overflow(page)).toBe(0);

    expect(await smallTargets(page, "main")).toEqual([]);
  });

test("a league's five sections are a bottom bar that fits, the one on screen marked", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/activity");

  const bar = page.locator("nav[aria-label=Sections]:visible");

  await expect(bar).toBeVisible();

  const box = await bar.boundingBox();

  expect(box && box.y + box.height).toBe(page.viewportSize()?.height);

  // Activity is a tab of League, so League is the section marked.
  await expect(bar.getByRole("link")).toHaveText(["Today", "Roster", "Players", "Trades", "League"]);

  await expect(bar.getByRole("link", { name: "League" })).toHaveAttribute("aria-current", "page");


  // Every one on screen, with nothing to scroll.
  for (const link of await bar.getByRole("link").all()) await expect(link).toBeInViewport({ ratio: 1 });

  expect(await bar.evaluate((nav) => nav.scrollWidth - nav.clientWidth)).toBe(0);

  expect(await smallTargets(page, "nav")).toEqual([]);
});

test("a league's page opens on one compact header: the switcher, the dot, the page's own controls", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1");

  // No app bar above it: the league's name is the heading, and the way to another league.
  await expect(page.getByRole("button", { name: "Menu" })).toBeHidden();

  const header = page.locator("main header").first();
  const switcher = header.getByRole("button", { name: /switch league/ });

  await expect(switcher).toBeVisible();

  const height = (await header.boundingBox())?.height ?? Infinity;

  expect(height).toBeLessThan(120);

  await switcher.click();

  const leagues = page.getByRole("dialog", { name: "Leagues" });

  await expect(leagues.getByRole("link", { name: /Settings/ })).toBeVisible();

  // Light and dark, which the league pages on a phone have no rail for.
  await expect(leagues.getByRole("button", { name: /^(Dark|Light)$/ })).toBeVisible();

  expect(await smallTargets(page, "[role=dialog]")).toEqual([]);
});

test("a daily league's header is one line: the switcher, the freshness dot, a week's stepper and a day's", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nba-yahoo/D1");

  const header = page.locator("main header").first();
  const switcher = header.getByRole("button", { name: /switch league/ });
  const week = header.getByRole("group", { name: "Week" });
  const day = header.getByRole("group", { name: "Day" });

  await expect(day.getByText("Sat 5", { exact: true })).toBeVisible();

  await expect(week.getByText("Wk 7", { exact: true })).toBeVisible();

  await expect(header.getByRole("button", { name: "Live" })).toBeVisible();

  // One line: each control's middle within a few pixels of the switcher's (a second line sits 40+ below), and the bar a line tall.
  const middle = async (at: typeof switcher) => {
    const box = await at.boundingBox();

    return box ? Math.round(box.y + box.height / 2) : NaN;
  };

  const line = await middle(switcher);

  for (const control of [week, day]) expect(Math.abs((await middle(control)) - line)).toBeLessThanOrEqual(8);

  expect((await header.boundingBox())?.height).toBeLessThan(70);

  // Another day than today: its label is the way back, a full finger's size.
  await expect(day.getByRole("button", { name: /Back to today/ })).toBeVisible();

  expect(await overflow(page)).toBe(0);

  expect(await smallTargets(page, "main header")).toEqual([]);
});

test("the schedule grid keeps the club, games, fits and off-nights on screen, its days scrolling beside them", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nba-yahoo/D1/grid");

  const table = page.getByRole("table", { name: "Schedule grid" });

  const pinned = ["Team", "Games", "Fits", "Off"].map((column) => table.getByRole("button", { name: new RegExp(`Sort by ${column}`) }));

  await expect(table.getByRole("link", { name: /^ATL free agents/ })).toBeVisible();

  // The answer first: its one line on the first screen, before any scrolling.
  await expect(page.locator("main").getByText(/Most games that fit your lineup/)).toBeInViewport({ ratio: 1 });

  expect(await overflow(page)).toBe(0);

  expect(await smallTargets(page, "main")).toEqual([]);

  // The days run past the screen inside the table's own scroller, not the page.
  const scroller = table.locator("xpath=..");

  expect(await scroller.evaluate((element) => element.scrollWidth - element.clientWidth)).toBeGreaterThan(0);

  await scroller.evaluate((element) => element.scrollTo({ left: element.scrollWidth }));

  await table.locator("thead").scrollIntoViewIfNeeded();

  for (const heading of pinned) await expect(heading).toBeInViewport({ ratio: 1 });

  await expect(table.getByRole("button", { name: /Sort by Sun 13/ })).toBeInViewport();
});

test("a free agent's drawer, its watchlist star included, has no target under 44px", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/players");

  await page.locator("main").getByRole("cell").getByText("Wide Nine").click();

  const drawer = page.getByRole("dialog");

  await expect(drawer.getByRole("button", { name: "Watch for a role opening" })).toBeVisible();

  expect(await smallTargets(page, "[role=dialog]")).toEqual([]);
});

test("a drawer takes the whole screen", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/activity");

  await page.getByRole("button", { name: /Rival ↔ Me/ }).click();

  const drawer = page.getByRole("dialog");

  await expect(drawer).toBeVisible();

  // Once it has slid in.
  await expect.poll(() => drawer.boundingBox()).toMatchObject({ x: 0, y: 0, ...page.viewportSize() });
});

test("a tap on cut text says it whole, and the next tap elsewhere puts it away", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/standings");

  await expect(page.locator("main").getByText("1,312.6").first()).toBeVisible();

  // Text cut short that is no control: what a page draws with `truncate`.
  await page.locator("main").evaluate((main) => {
    const cut = document.createElement("p");

    cut.className = "truncate";

    cut.style.width = "6rem";

    cut.dataset.cut = "";

    cut.textContent = "The Extraordinarily Long Team Name FC";

    main.prepend(cut);
  });

  await page.locator("[data-cut]").tap();

  await expect(page.locator("[data-clip-tip]")).toHaveText("The Extraordinarily Long Team Name FC");

  await page.locator("main").tap({ position: { x: 300, y: 600 } });

  await expect(page.locator("[data-clip-tip]")).toBeHidden();
});
