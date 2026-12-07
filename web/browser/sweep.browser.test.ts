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
          if (cell.colSpan === 1 && cell.offsetWidth > 0 && cell.scrollWidth > cell.clientWidth + 1) found.push(`a cell runs past its column: ${name(cell)}`);

      // A phone stacks each row under its labels, every figure shown: the rest is a laptop's columns.
      if (!laptop) {
        const hidden = [...(table.tBodies[0]?.rows[0]?.cells ?? [])].filter((cell) => getComputedStyle(cell).display === "none");

        if (hidden.length) found.push(`a stacked row hides ${hidden.length} of its figures`);

        continue;
      }

      const headings = [...(table.tHead?.rows[0]?.cells ?? [])];

      /** The box of what `element` draws: its text and the boxes it holds, not its padding. */
      const drawn = (element: Element) => {
        const range = document.createRange();

        range.selectNodeContents(element);

        return range.getBoundingClientRect();
      };

      // Each heading over its column: flush left with its cells' content, or flush right in a column of figures.
      for (const [i, heading] of headings.entries()) {
        if (heading.offsetWidth === 0) continue;

        const label = heading.querySelector("[data-heading]") ?? heading;
        const right = heading.hasAttribute("data-numeric");
        const words = drawn(label);
        const edge = right ? Math.min(words.right, label.getBoundingClientRect().right) : words.left;

        for (const row of table.tBodies[0]?.rows ?? []) {
          const cell = row.cells[i];

          if (!cell || cell.colSpan !== 1 || !cell.textContent?.trim()) continue;

          // The name's note on folded columns sits at the cell's far edge, apart from its content.
          const content = cell.firstElementChild && !cell.firstElementChild.hasAttribute("data-fold-note") ? drawn(cell.firstElementChild) : drawn(cell);
          const off = right ? content.right - edge : content.left - edge;

          if (Math.abs(off) > 2) {
            found.push(`a heading is not over its column: "${heading.textContent?.trim()}" ${Math.round(off)}px from "${cell.textContent.trim().slice(0, 20)}"`);

            break;
          }
        }
      }

      // A heading is cut only where the table has no room: it folds columns, scrolls, or cuts its own words too.
      const cut = headings.flatMap((heading) => {
        const label = heading.querySelector<HTMLElement>("[data-heading]");

        return label && heading.offsetWidth > 0 && label.scrollWidth > label.clientWidth ? [heading.textContent?.trim()] : [];
      });

      const tight =
        table.hasAttribute("data-folding") ||
        scroller.scrollWidth > scroller.clientWidth ||
        [...table.tBodies[0]!.querySelectorAll<HTMLElement>(".truncate")].some((text) => text.offsetWidth > 0 && text.scrollWidth > text.clientWidth);

      if (cut.length && !tight) found.push(`headings cut while the table has room: ${cut.join(", ")}`);
    }

    // Every destination in a navigation or tab row whole on screen: none past the edge, none cut by a scroller.
    for (const tab of document.querySelectorAll<HTMLElement>("nav a, [role=tablist] [role=tab]")) {
      const box = tab.getBoundingClientRect();

      if (box.width === 0) continue;

      let inside = box.left >= -0.5 && box.right <= screen + 0.5;

      for (let up = tab.parentElement; inside && up && up !== document.body; up = up.parentElement) {
        if (getComputedStyle(up).overflowX === "visible") continue;

        const room = up.getBoundingClientRect();

        inside = box.left >= room.left - 0.5 && box.right <= room.right + 0.5;
      }

      if (!inside) found.push(`a destination is cut or off screen: "${tab.textContent?.trim()}"`);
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
