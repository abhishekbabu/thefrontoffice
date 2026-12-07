import { expect, test } from "@playwright/test";
import { serveApi } from "./api";

test("on a desktop the rail sits in the narrow left column and the page fills the rest", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/today");

  const rail = await page.locator("nav").first().boundingBox();

  const main = await page.locator("main").boundingBox();

  expect(rail).not.toBeNull();

  expect(main).not.toBeNull();

  if (!rail || !main) return;

  expect(rail.x).toBe(0);

  expect(main.x).toBeGreaterThanOrEqual(rail.x + rail.width - 1);

  expect(main.width).toBeGreaterThan(rail.width * 2);
});
