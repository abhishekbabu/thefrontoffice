/**
 * Season's playoff race (`components/league/season/race.ts`) and injury line
 * (`injuries.ts`), against the stress season in `optional-pages.ts`: each on a
 * phone's first screen, and each expand — long names, many weeks, long lines —
 * opening inside the page, at a laptop's width and a phone's, and the race
 * answering after the luck moving nothing below it.
 */
import { serveApi } from "./api";
import { expect, test } from "./suite";

declare global {
  interface Window {
    /** The layout shift summed since the page started. */
    shifted: number;
  }
}

const SEASON = "/nba-yahoo/D1/season";

const WIDTHS = [
  { name: "laptop", width: 1280, height: 800 },
  { name: "phone", width: 390, height: 844 },
] as const;

for (const { name, width, height } of WIDTHS)
  test.describe(`at a ${name}'s width`, () => {
    test.use({ viewport: { width, height } });

    test("the injury line sits on the first screen and opens inside the page", async ({ page }) => {
      await serveApi(page);

      await page.goto(SEASON);

      const line = page.locator("main summary").filter({ hasText: "Injuries" });

      await expect(line).toBeVisible();

      expect((await line.boundingBox())!.y + (await line.boundingBox())!.height).toBeLessThanOrEqual(height);

      await line.click();

      const absent = page.locator("main details[open]").getByText("Jabari Smith Jr.", { exact: true });

      await expect(absent).toBeVisible();

      const overflow = await page.evaluate(() => {
        const root = document.documentElement;
        const open = document.querySelector("main details[open]")!;
        const past = [...open.querySelectorAll("*")].filter((element) => element.getBoundingClientRect().right > root.clientWidth + 1);

        return { page: root.scrollWidth - root.clientWidth, past: past.length };
      });

      expect(overflow).toEqual({ page: 0, past: 0 });
    });

    test("your race sits on the first screen, and every team's opens inside the page", async ({ page }) => {
      await serveApi(page);

      await page.goto(SEASON);

      const yours = page.locator("main p").filter({ hasText: "Clinches with a win, or a loss and" }).first();

      await expect(yours).toBeVisible();

      expect((await yours.boundingBox())!.y + (await yours.boundingBox())!.height).toBeLessThanOrEqual(height);

      await page.locator("main summary").filter({ hasText: "other teams" }).click();

      await expect(page.locator("main details[open]").getByText("Rim Protection Racket", { exact: true })).toBeVisible();

      const overflow = await page.evaluate(() => {
        const root = document.documentElement;
        const open = document.querySelector("main details[open]")!;
        const past = [...open.querySelectorAll("*")].filter((element) => element.getBoundingClientRect().right > root.clientWidth + 1);

        return { page: root.scrollWidth - root.clientWidth, past: past.length };
      });

      expect(overflow).toEqual({ page: 0, past: 0 });
    });

    test("the race answering last moves nothing below it", async ({ page }) => {
      await serveApi(page);

      // Answered well after the luck, as a slow simulation would be: the page waits for it rather than drawing twice.
      // How current the league is answers after the page's first paint too, as on a slow runner, where the
      // header's dot arriving into nothing pushed the loading bar down by the 3px it is taller than the name.
      for (const [read, wait] of [
        ["race", 400],
        ["freshness", 200],
      ] as const)
        await page.route(`**/api/**/${read}`, async (route) => {
          await new Promise((resolve) => setTimeout(resolve, wait));

          await route.fallback();
        });

      await page.addInitScript(() => {
        window.shifted = 0;

        new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) if ("value" in entry) window.shifted += Number(entry.value);
        }).observe({ type: "layout-shift", buffered: true });
      });

      await page.goto(SEASON);

      await expect(page.locator("main p").filter({ hasText: "Clinches with a win, or a loss and" }).first()).toBeVisible();

      await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));

      expect(await page.evaluate(() => window.shifted)).toBe(0);
    });
  });
