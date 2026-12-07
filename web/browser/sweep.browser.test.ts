/**
 * Every page the fixtures' leagues offer, at a laptop's width and a phone's,
 * held to what the shared components promise (`components/ui/`), so a new page
 * is checked by being a page: no sideways scroll of the page, nothing past the
 * screen's edge, no chip cut, a data table that fits a laptop without
 * scrolling, no cell running into the next, and nothing moved as the page's
 * data arrives.
 *
 * The pages are the league's own list (`OFFERED` in `api.ts`, from `lib/views.ts`),
 * each offered as the navigation offers it, so a page added there is swept here without a line
 * written for it — and fails the suite's own check until the fixtures
 * (`api.ts`) answer what it asks.
 */
import type { Page } from "@playwright/test";
import { OFFERED, serveApi } from "./api";
import { smallTargets } from "./checks";
import { expect, test } from "./suite";

/** What any page's arrival may move, in layout-shift score: a whisker, never a block of content. */
const SHIFT_BUDGET = 0.05;

const PATHS = ["/", "/settings", ...OFFERED];

const WIDTHS = [
  { name: "laptop", width: 1280, height: 800 },
  { name: "phone", width: 390, height: 844 },
] as const;

declare global {
  interface Window {
    /** The layout shift summed since the page started. */
    swept: number;
  }
}

/** Sum every layout shift from the page's first paint, input or not. */
const COUNT_SHIFTS = () => {
  window.swept = 0;

  new PerformanceObserver((list) => {
    for (const entry of list.getEntries()) if ("value" in entry) window.swept += Number(entry.value);
  }).observe({ type: "layout-shift", buffered: true });
};

/** Once the page has its data: no loading bar left in it, and two frames drawn since. */
async function settled(page: Page) {
  await expect(page.locator("main [role=status][aria-live=polite]")).toHaveCount(0);

  await expect(page.locator("main")).not.toBeEmpty();

  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
}

/** Everything wrong with the page as drawn, each said by what and where. */
const faults = (page: Page, laptop: boolean) =>
  page.evaluate((laptop) => {
    const found: string[] = [];
    const root = document.documentElement;
    const main = document.querySelector("main");
    const screen = root.clientWidth;
    const name = (element: Element) => `<${element.tagName.toLowerCase()} class="${String(element.getAttribute("class")).slice(0, 60)}"> "${element.textContent?.trim().slice(0, 30)}"`;

    if (root.scrollWidth > screen) found.push(`the page scrolls sideways: ${root.scrollWidth} > ${screen}`);

    if (main && main.scrollWidth > main.clientWidth) found.push(`the page column scrolls sideways: ${main.scrollWidth} > ${main.clientWidth}`);

    /** Whether something between `element` and the page clips or scrolls it, which is then its own to show. */
    const held = (element: Element) => {
      for (let up = element.parentElement; up && up !== document.body; up = up.parentElement) if (getComputedStyle(up).overflowX !== "visible") return true;

      return false;
    };

    for (const element of document.querySelectorAll("main *")) {
      const box = element.getBoundingClientRect();

      if (box.width > 0 && box.right > screen + 1 && !held(element)) {
        found.push(`past the screen's edge: ${name(element)} at ${Math.round(box.right)}`);

        break;
      }
    }

    // A chip is never cut: a badge or pill holding text narrower than it.
    for (const chip of document.querySelectorAll<HTMLElement>("main .rounded-full, main .rounded-sm"))
      if (chip.offsetParent !== null && chip.textContent?.trim() && chip.scrollWidth > chip.clientWidth) found.push(`a cut chip: ${name(chip)}`);

    for (const table of document.querySelectorAll<HTMLTableElement>("main table[data-stack]")) {
      if (table.offsetParent === null) continue;

      const scroller = table.parentElement!;

      // A data table fits a laptop by itself, folding what it must.
      if (laptop && scroller.scrollWidth > scroller.clientWidth) found.push(`a data table scrolls on a laptop: ${scroller.scrollWidth} > ${scroller.clientWidth}`);

      for (const row of table.tBodies[0]?.rows ?? [])
        for (const cell of row.cells)
          if (laptop && cell.colSpan === 1 && cell.offsetWidth > 0 && cell.scrollWidth > cell.clientWidth + 1) found.push(`a cell runs past its column: ${name(cell)}`);
    }

    return [...new Set(found)];
  }, laptop);

for (const { name, width, height } of WIDTHS)
  test.describe(`at a ${name}'s width`, () => {
    test.use({ viewport: { width, height } });

    for (const path of PATHS)
      test(`${path} keeps every shared component's promise`, async ({ page }) => {
        await serveApi(page);

        await page.addInitScript(COUNT_SHIFTS);

        await page.goto(path);

        await settled(page);

        expect(await faults(page, name === "laptop")).toEqual([]);

        // Every control a finger's size on a phone, built into the control.
        expect(name === "phone" ? await smallTargets(page, "main") : [], "controls under 44px").toEqual([]);

        expect(await page.evaluate(() => window.swept), "layout shift as the page's data arrived").toBeLessThan(SHIFT_BUDGET);

        // At its widest: a table's folded columns shown (a category league's Stats), held to the same.
        const more = page.locator("main").getByRole("button", { name: "Stats", exact: true, pressed: false }).filter({ visible: true });

        const widest = async () => {
          await more.first().click();

          await settled(page);

          return faults(page, name === "laptop");
        };

        expect((await more.count()) > 0 ? await widest() : [], "with every column shown").toEqual([]);
      });
  });
