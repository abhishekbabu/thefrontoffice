import type { Locator } from "@playwright/test";
import { expect, test } from "./suite";
import { serveApi } from "./api";
import type { PlayerDetail } from "@/lib/types";
import { playerDetail } from "@/test/players";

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

/** A table of `weeks` rows, in `tab`: enough of them and the drawer scrolls. */
const byWeek = (title: string, tab: string, weeks: number): PlayerDetail["tables"][number] => ({
  title,
  tab,
  columns: ["Pts"],
  rows: Array.from({ length: weeks }, (_, i) => ({ label: `Week ${i + 1}`, values: ["18.4"], tone: "neutral", better: "higher", best: [] })),
  absent: "—",
});

/** How tall the drawer's scrolling content is. */
const drawerHeight = (dialog: Locator) =>
  dialog.evaluate((element) => {
    const scroller = [element, ...element.querySelectorAll("*")].find(
      (e) => ["auto", "scroll"].includes(getComputedStyle(e).overflowY) && e.scrollHeight > e.clientHeight,
    );

    return scroller?.scrollHeight ?? 0;
  });

test("a tab read only once opened holds the drawer's height while it loads", async ({ page }) => {
  const star = playerDetail({
    player_id: "qb1",
    name: "Star QB",
    position: "QB",
    team: "BUF",
    tabs: ["Overview", "Game log"],
    deferred: ["Game log"],
    tables: [byWeek("By week", "Overview", 30)],
  });

  let answer = () => {};

  const answered = new Promise<void>((resolve) => (answer = resolve));

  await page.route("**/players/qb1", (route) => route.fulfill({ json: star }));

  await page.route("**/players/qb1/sections/**", async (route) => {
    await answered;

    await route.fulfill({ json: { ...star, tables: [byWeek("Game log", "Game log", 3)] } });
  });

  await page.getByRole("button", { name: /Rival ↔ Me/ }).click();

  await trade(page).getByRole("button", { name: /Star QB/ }).click();

  const drawer = page.getByRole("dialog", { name: "Star QB" });

  await expect(drawer.getByText("Week 30")).toBeVisible();

  const before = await drawerHeight(drawer);

  expect(before, "the first tab is long enough to scroll").toBeGreaterThan(0);

  await drawer.getByRole("tab", { name: "Game log" }).click();

  await expect(drawer.getByRole("tab", { name: "Game log" })).toHaveAttribute("aria-selected", "true");

  await expect(drawer.getByRole("status").filter({ has: page.getByRole("progressbar") })).toBeVisible();

  // Every frame while the tab loads: no shorter than the tab it replaced.
  for (let i = 0; i < 12; i++) {
    expect(await drawerHeight(drawer)).toBeGreaterThanOrEqual(before - 1);

    await page.evaluate(() => new Promise(requestAnimationFrame));
  }

  answer();

  await expect(drawer.getByText("Week 3", { exact: true })).toBeVisible();

  await expect(drawer.getByText("Week 30")).toBeHidden();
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
