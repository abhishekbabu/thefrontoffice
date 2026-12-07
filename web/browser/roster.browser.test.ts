import type { Page } from "@playwright/test";
import { classicScrollbars, expect, SHOWN_SCROLLBARS, test } from "./suite";
import { serveApi } from "./api";

// Scrollbars drawn, as a visitor sees them, for the test where they take room.
test.use({ viewport: { width: 1280, height: 800 }, ...SHOWN_SCROLLBARS });

/** The roster's table neither scrolls nor scrolls the page, and its status chips read in full. */
async function fits(page: Page) {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/roster");

  const table = page.locator("main table").first();

  await expect(table).toBeVisible();

  // The table's own scroller (`Table` wraps it in one) and the page: neither runs past its width.
  const overflow = await table.evaluate((element) => {
    const scroller = element.parentElement!;

    const root = document.documentElement;

    return { table: scroller.scrollWidth - scroller.clientWidth, page: root.scrollWidth - root.clientWidth };
  });

  expect(overflow).toEqual({ table: 0, page: 0 });

  // A status chip reads in full where its column has the room.
  const chip = table.getByText("boost → 12 Dec").first();

  expect(await chip.evaluate((element) => element.scrollWidth <= element.clientWidth)).toBe(true);
}

test("a roster fits a 1280px laptop beside the rail, with no sideways scroll", async ({ page }) => {
  await fits(page);
});

// The page column keeps a scrollbar's room on every page, so a short page and a long one
// share their edges; the rail gives it back, so the roster loses none of its width to it.
test.describe("where scrollbars take room", () => {
  test("a roster fits a 1280px laptop", async ({ page }) => {
    await classicScrollbars(page);

    await fits(page);

    expect(await page.locator("main").evaluate((main: HTMLElement) => main.offsetWidth - main.clientWidth)).toBeGreaterThan(0);
  });
});

test("an unmarked row offers its lock only on hover, so a marked one stands out", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/roster");

  const row = page.locator("main table tbody tr").first();

  const lock = row.getByRole("button", { name: "Mark untouchable" });

  await expect(lock).toHaveCSS("opacity", "0");

  await row.hover();

  await expect(lock).toHaveCSS("opacity", "1");
});
