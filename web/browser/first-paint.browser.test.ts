import { expect, test } from "@playwright/test";
import { serveApi } from "./api";

test("the shell paints from the page before the app's script has run, and gives way once it renders", async ({ page }) => {
  await serveApi(page);

  // The app's own modules held back: what shows is the page alone.
  let release = (): void => {};
  const held = new Promise<void>((resolve) => (release = resolve));

  await page.route("**/assets/*.js", async (route) => {
    await held;

    await route.continue();
  });

  await page.goto("/nfl-sleeper/L1/activity", { waitUntil: "commit" });

  const boot = page.locator("#boot");

  await expect(boot).toBeVisible();

  await expect(boot).toContainText("The Front Office");

  release();

  await expect(page.locator("#root nav").first()).toBeVisible();

  await expect(boot).toBeHidden();
});
