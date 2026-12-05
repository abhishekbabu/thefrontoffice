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

/** The controls in `scope` a finger cannot reliably hit: under 44px either way, counting a margin drawn to take the tap. */
const smallTargets = (page: Page, scope: string) =>
  page.evaluate((selector) => {
    const small: string[] = [];

    for (const element of document.querySelectorAll(`${selector} :is(a[href], button)`)) {
      const box = element.getBoundingClientRect();

      if (box.width === 0) continue;

      const after = getComputedStyle(element, "::after");
      const grow = (side: string) => (after.position === "absolute" ? Math.max(0, -parseFloat(side) || 0) : 0);
      const width = box.width + grow(after.left) + grow(after.right);
      const height = box.height + grow(after.top) + grow(after.bottom);

      if (width < 44 || height < 44) small.push(`${element.textContent?.trim() || element.getAttribute("aria-label")}: ${width}x${height}`);
    }

    return small;
  }, scope);

/** Each page, by what shows once its data is in. */
const PAGES = {
  "/": "Sunday Money",
  "/settings": "Settings",
  "/nfl-sleeper/L1": "Christian McCaffrey-Longname Junior",
  "/nfl-sleeper/L1/activity": "Rival ↔ Me",
};

for (const [path, shown] of Object.entries(PAGES))
  test(`${path} fits a phone's width`, async ({ page }) => {
    await serveApi(page);

    await page.goto(path);

    await expect(page.locator("main").getByText(shown).first()).toBeVisible();

    expect(await overflow(page)).toBe(0);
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

test("a drawer takes the whole screen", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/activity");

  await page.getByRole("button", { name: /Rival ↔ Me/ }).click();

  const drawer = page.getByRole("dialog");

  await expect(drawer).toBeVisible();

  // Once it has slid in.
  await expect.poll(() => drawer.boundingBox()).toMatchObject({ x: 0, y: 0, ...page.viewportSize() });
});
