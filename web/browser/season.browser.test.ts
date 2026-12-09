/**
 * Season's playoff race (`components/league/season/race.ts`) and injury line
 * (`injuries.ts`), against the stress season in `optional-pages.ts`: each on a
 * phone's first screen, and each expand — long names, many weeks, long lines —
 * opening inside the page, at a laptop's width and a phone's.
 */
import { serveApi } from "./api";
import { expect, test } from "./suite";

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
  });
