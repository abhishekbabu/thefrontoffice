import { expect, test } from "@playwright/test";
import { serveApi } from "./api";

const trade = (page: import("@playwright/test").Page) => page.getByRole("dialog", { name: "Trade by Rival ↔ Me" });

/** Whether focus is inside the open dialog. */
const focusInDialog = (page: import("@playwright/test").Page) =>
  page.evaluate(() => document.activeElement?.closest("[role=dialog]") !== null);

/** Whether `locator`'s element sits under an `inert` one, or is one. */
const inert = (locator: import("@playwright/test").Locator) => locator.evaluate((element) => element.closest("[inert]") !== null);

test.beforeEach(async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/activity");
});

test("a drawer opens in the top layer, takes focus, keeps it, leaves the page inert, and Escape hands it back", async ({
  page,
}) => {
  const row = page.getByRole("button", { name: /Rival ↔ Me/ });

  await row.click();

  await expect(trade(page)).toBeVisible();

  await expect(trade(page)).toHaveAttribute("aria-modal", "true");

  // In the browser's top layer, so no page width cap or transform can reach it.
  expect(await page.locator("[data-dialog-portal]").evaluate((portal) => portal.matches(":popover-open"))).toBe(true);

  await expect.poll(() => focusInDialog(page)).toBe(true);

  // The page behind can be neither read nor reached while it is open: the rail,
  // and the row that opened it. (The drawer's own ancestors cannot be inert.)
  expect(await inert(page.locator("nav").first())).toBe(true);

  expect(await inert(row)).toBe(true);

  for (let i = 0; i < 8; i++) await page.keyboard.press("Tab");

  expect(await focusInDialog(page)).toBe(true);

  for (let i = 0; i < 8; i++) await page.keyboard.press("Shift+Tab");

  expect(await focusInDialog(page)).toBe(true);

  // Focus moved by the keyboard shows the focused control's tooltip, and the
  // first Escape closes the tooltip alone, leaving the drawer open.
  const tooltip = page.locator("[data-open][data-side]");

  await expect(tooltip.first()).toBeAttached();

  await page.keyboard.press("Escape");

  await expect(tooltip).toHaveCount(0);

  await expect(page.locator("[data-dialog-portal]")).toHaveCount(1);

  await page.keyboard.press("Escape");

  await expect(trade(page)).toBeHidden();

  await expect(row).toBeFocused();

  expect(await inert(row)).toBe(false);
});

test("drawers nest one level a click, and Back returns", async ({ page }) => {
  await page.getByRole("button", { name: /Rival ↔ Me/ }).click();

  await trade(page).getByRole("button", { name: /Star QB/ }).click();

  const star = page.getByRole("dialog", { name: "Star QB" });

  await expect(star).toBeVisible();

  await expect(page.getByRole("dialog")).toHaveCount(1);

  await star.getByRole("button", { name: "Trade · Rival ↔ Me" }).click();

  await expect(trade(page)).toBeVisible();

  await expect(page.getByRole("dialog")).toHaveCount(1);
});
