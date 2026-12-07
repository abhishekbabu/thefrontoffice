import { expect, test } from "@playwright/test";
import { serveApi } from "./api";

test.use({ viewport: { width: 1280, height: 800 } });

test("a roster fits a 1280px laptop beside the rail, with no sideways scroll", async ({ page }) => {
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
});
