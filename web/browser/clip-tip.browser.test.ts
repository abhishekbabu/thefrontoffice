/**
 * Text cut short says itself whole on hover, with nothing on the page wiring
 * it (`components/ui/overlays/clip-tip.ts`): any truncated text, anywhere,
 * pinned against an edge of the screen, opens a tooltip of its full text
 * inside the screen; text that fits opens none; and no chip is ever cut.
 */
import type { Locator } from "@playwright/test";
import { expect, test } from "./suite";
import { serveApi } from "./api";

const MARGIN = 8;

test.use({ viewport: { width: 1280, height: 800 } });

const EDGES = ["left: 0; top: 50%", "right: 0; top: 50%", "bottom: 0; right: 0", "top: 0; left: 0"];

/** A name in the roster, cut to a sliver and pinned where `at` says, above everything else. */
async function cut(name: Locator, at: string, width = "3rem") {
  await name.evaluate(
    (element, [style, max]) => element.setAttribute("style", `position: fixed; z-index: 2147483647; max-width: ${max}; ${style}`),
    [at, width] as const,
  );
}

for (const at of EDGES)
  test(`cut text pinned at ${at} says itself whole inside the screen`, async ({ page }) => {
    await serveApi(page);

    await page.goto("/nfl-sleeper/L1/roster");

    const name = page.locator("main table tbody span.truncate").filter({ hasText: "Shai Gilgeous-Alexander" }).first();

    await expect(name).toBeVisible();

    await cut(name, at);

    await name.hover();

    const tip = page.locator("[data-clip-tip]");

    await expect(tip).toBeVisible();

    await expect(tip).toHaveText("Shai Gilgeous-Alexander");

    const box = await tip.evaluate((element) => {
      const { left, top, right, bottom } = element.getBoundingClientRect();

      return { left, top, right, bottom, width: document.documentElement.clientWidth, height: document.documentElement.clientHeight };
    });

    expect(box.left).toBeGreaterThanOrEqual(MARGIN - 0.5);

    expect(box.top).toBeGreaterThanOrEqual(MARGIN - 0.5);

    expect(box.width - box.right).toBeGreaterThanOrEqual(MARGIN - 0.5);

    expect(box.height - box.bottom).toBeGreaterThanOrEqual(MARGIN - 0.5);
  });

test("text that fits opens no tooltip, and moving off cut text closes its own", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/roster");

  const name = page.locator("main table tbody span.truncate").filter({ hasText: "Wide Nine" }).first();

  await expect(name).toBeVisible();

  await name.hover();

  await expect(page.locator("[data-clip-tip]")).toBeHidden();

  await cut(name, "left: 40%; top: 40%", "2rem");

  await name.hover();

  await expect(page.locator("[data-clip-tip]")).toBeVisible();

  await page.mouse.move(5, 795);

  await expect(page.locator("[data-clip-tip]")).toBeHidden();
});

test("no chip on the roster is cut", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/roster");

  await expect(page.locator("main table").first()).toBeVisible();

  const cutChips = await page.evaluate(() =>
    [...document.querySelectorAll<HTMLElement>("main .rounded-full, main .rounded-sm")]
      .flatMap((chip) => (chip.offsetParent !== null && chip.textContent?.trim() && chip.scrollWidth > chip.clientWidth ? [chip.textContent] : [])),
  );

  expect(cutChips).toEqual([]);
});
