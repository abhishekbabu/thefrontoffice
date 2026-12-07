import { expect, test } from "@playwright/test";
import { serveApi } from "./api";

test.use({ viewport: { width: 1280, height: 800 } });

test("a two-week schedule grid fits a 1280px laptop: its days scroll inside the table, the club staying put", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nba-yahoo/D1/grid");

  const table = page.getByRole("table", { name: "Schedule grid" });

  const club = table.getByRole("link", { name: /^ATL free agents/ });

  await expect(club).toBeVisible();

  // Fourteen days, each a column after the club, its three figures and back-to-backs.
  await expect(table.locator("thead tr").first().locator("th")).toHaveCount(5 + 14);

  const scroller = table.locator("xpath=..");

  const before = await club.boundingBox();

  await scroller.evaluate((element) => element.scrollTo({ left: element.scrollWidth }));

  const sideways = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

  expect(sideways).toBe(0);

  expect((await club.boundingBox())?.x).toBe(before?.x);

  // The last day is reachable, and the club's figures still beside it.
  await expect(table.getByRole("button", { name: /Sort by Sun 13/ })).toBeInViewport();

  await expect(table.getByRole("button", { name: /Sort by Fits/ })).toBeInViewport();
});
