/**
 * Every floating panel opens inside the screen: the league switcher and the
 * freshness dot's note (the kit's popover, placed with a margin from each
 * edge), at a laptop's width and a phone's, as tooltips are
 * (`tooltip.browser.test.ts`) and cut text's (`clip-tip.browser.test.ts`).
 */
import type { Locator } from "@playwright/test";
import { expect, test } from "./suite";
import { serveApi } from "./api";

/** What a floating panel keeps between itself and the screen's edge, less a hair for fractional pixels. */
const MARGIN = 8 - 0.5;

/** The open panel's box once its opening animation has finished, against the screen. */
const placed = (panel: Locator) =>
  panel.evaluate(async (element) => {
    // Settled, not only finished: an opening a later frame replaces is cancelled, not finished.
    await Promise.allSettled(element.getAnimations({ subtree: true }).map((animation) => animation.finished));

    const { left, top, right, bottom } = element.getBoundingClientRect();

    return { left, top, right: document.documentElement.clientWidth - right, bottom: document.documentElement.clientHeight - bottom };
  });

/** Each panel, where it opens from; the freshness note is the phone's, a laptop showing it as a band. */
const PANELS = {
  "the league switcher": { path: "/nfl-sleeper/L1/roster", open: (main: Locator) => main.getByRole("button", { name: /switch league/ }), phone: false },
  "the freshness note": { path: "/nba-yahoo/D1/roster", open: (main: Locator) => main.locator("[data-freshness]").filter({ visible: true }), phone: true },
} as const;

for (const [width, height] of [
  [1280, 800],
  [390, 844],
] as const)
  for (const [panel, { path, open, phone }] of Object.entries(PANELS))
    test(`${panel} opens inside a ${width}px screen`, async ({ page }) => {
      test.skip(phone && width > 390, "a laptop shows it as a band, not a panel");

      await page.setViewportSize({ width, height });

      await serveApi(page);

      await page.goto(path);

      const trigger = open(page.locator("main")).first();

      await expect(trigger).toBeVisible();

      await trigger.click();

      const popup = page.locator("[role=dialog]").filter({ visible: true }).last();

      await expect(popup).toBeVisible();

      const edges = await placed(popup);

      for (const [edge, room] of Object.entries(edges)) expect(room, `past the ${edge} edge`).toBeGreaterThanOrEqual(MARGIN);
    });
