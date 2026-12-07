/**
 * No tooltip runs off the screen: each kind the app draws, opened from a
 * control pinned against every edge, on a desktop and (as `webkit-iphone`) a
 * phone, keeps its whole box and every line of its text inside the viewport.
 */
import { type Locator, type Page } from "@playwright/test";
import { expect, test } from "./suite";
import { serveApi } from "./api";

/** What every tooltip keeps between itself and the edge of the screen. */
const MARGIN = 8;

/** Its widest: 20rem, or the screen less a margin either side. */
const WIDEST = 320;

/** Where a trigger is pinned before its tooltip opens: against each edge, and into the corners. */
const EDGES = {
  left: "left: 0; top: 50%",
  right: "right: 0; top: 50%",
  bottom: "bottom: 0; left: 50%",
  "bottom-right": "bottom: 0; right: 0",
  "top-left": "top: 0; left: 0",
} as const;

/**
 * The tooltips the app draws, each where it shows: a note on text, the longest
 * a row carries (the roster's role chip, which a phone's roster says in words
 * instead), a note on a badge, and an icon control's name.
 */
const TRIGGERS = {
  "a role chip's note": {
    path: "/nfl-sleeper/L1/roster",
    find: (page) => page.locator("main [data-hint]").filter({ hasText: /boost/ }).first(),
    phone: false,
  },
  "a pickup's note": {
    path: "/nfl-sleeper/L1/players",
    find: (page) => page.locator("main [data-hint]:visible").filter({ hasText: /keeper/i }).first(),
    phone: true,
  },
  "an icon control's name": {
    path: "/nfl-sleeper/L1/players",
    // An icon control, not a sortable heading: a heading sits in a pinned (sticky) table cell, whose stacking
    // context would hold a trigger pinned for the test under the page header.
    find: (page) => page.locator("main [data-tooltip-trigger]:not([data-hint]):not(th *):visible").first(),
    phone: true,
  },
} satisfies Record<string, { path: string; find: (page: Page) => Locator; phone: boolean }>;

/** Pin `trigger` against an edge of the screen, above everything else, as a control at that edge sits. */
const pin = (trigger: Locator, at: string) =>
  trigger.evaluate((element, style) => element.setAttribute("style", `position: fixed; z-index: 2147483647; ${style}`), at);

/**
 * The open tooltip's extent once it has settled: its box together with its
 * text's, since a line that will not wrap runs past the box it sits in.
 */
const extent = (tip: Locator) =>
  tip.evaluate(async (element) => {
    await Promise.all(element.getAnimations().map((animation) => animation.finished));

    const box = element.getBoundingClientRect();
    const range = document.createRange();

    range.selectNodeContents(element);

    const text = range.getBoundingClientRect();

    return {
      left: Math.min(box.left, text.left),
      top: Math.min(box.top, text.top),
      right: Math.max(box.right, text.right),
      bottom: Math.max(box.bottom, text.bottom),
      width: box.width,
      screen: { width: document.documentElement.clientWidth, height: document.documentElement.clientHeight },
    };
  });

for (const [kind, { path, find, phone }] of Object.entries(TRIGGERS))
  for (const [edge, at] of Object.entries(EDGES))
    test(`${kind} at the ${edge} edge opens inside the screen`, async ({ page, isMobile }) => {
      test.skip(isMobile && !phone, "a phone does not draw it");

      await serveApi(page);

      await page.goto(path);

      const trigger = find(page);

      await expect(trigger).toBeAttached();

      await pin(trigger, at);

      await trigger.hover();

      const tip = page.locator("[data-tip][data-open]");

      await expect(tip).toBeVisible();

      // Placed once it shows and again once measured: read it when two readings agree.
      let seen = await extent(tip);

      await expect
        .poll(async () => {
          const now = await extent(tip);

          const same = JSON.stringify(now) === JSON.stringify(seen);

          seen = now;

          return same;
        })
        .toBe(true);

      const { screen, ...box } = seen;
      // A hair under the margin, for layout on fractional pixels.
      const margin = MARGIN - 0.5;

      expect(box.left, "past the left edge").toBeGreaterThanOrEqual(margin);

      expect(box.top, "past the top edge").toBeGreaterThanOrEqual(margin);

      expect(screen.width - box.right, "past the right edge").toBeGreaterThanOrEqual(margin);

      expect(screen.height - box.bottom, "past the bottom edge").toBeGreaterThanOrEqual(margin);

      expect(box.width, "wider than it wraps at").toBeLessThanOrEqual(Math.min(WIDEST, screen.width - 2 * MARGIN) + 0.5);
    });
