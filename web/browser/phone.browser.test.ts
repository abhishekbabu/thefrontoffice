import { devices, expect, test, type Page } from "@playwright/test";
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
  "/nfl-sleeper/L1/schedule": "Nov 23",
  "/nfl-sleeper/L1/fixtures": "Star QB",
  "/nfl-sleeper/L1/rosters": "Wide Eight",
  "/nfl-sleeper/L1/trades": "Bad RB",
  "/nfl-sleeper/L1/free-agents": "Clears Wed 9 Dec",
  "/nfl-sleeper/L1/activity": "Rival ↔ Me",
  "/nfl-sleeper/L1/league": "1,312.6",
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

test("a league's views are a bottom bar of full-size targets, the one on screen marked", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/activity");

  const bar = page.getByRole("navigation", { name: "Views" });

  await expect(bar).toBeVisible();

  const box = await bar.boundingBox();

  expect(box && box.y + box.height).toBe(page.viewportSize()?.height);

  const current = bar.getByRole("link", { name: "Activity" });

  await expect(current).toHaveAttribute("aria-current", "page");

  // Scrolled into sight, though it comes after more views than fit across.
  await expect(current).toBeInViewport({ ratio: 0.9 });

  expect(await smallTargets(page, "nav")).toEqual([]);

  await page.getByRole("button", { name: "Menu" }).click();

  expect(await smallTargets(page, "#rail")).toEqual([]);
});

test("a free agent's drawer, its watchlist star included, has no target under 44px", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/free-agents");

  await page.locator("main").getByText("Wide Nine").click();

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
