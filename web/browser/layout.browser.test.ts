import { devices, type Page } from "@playwright/test";
import { classicScrollbars, expect, SCROLLBAR, SHOWN_SCROLLBARS, test } from "./suite";
import { serveApi } from "./api";

/**
 * Changing section, League tab or Players mode replaces the page and nothing
 * around it: the rail or the phone's bar, the page's header and its tab rows,
 * and the edge the content starts at stay where they were, every frame. And
 * what does move, as a page's content arrives under its header, stays under a
 * layout-shift budget.
 */

// Scrollbars drawn, as a visitor sees them: one appearing on a long page is a move too.
test.use(SHOWN_SCROLLBARS);

/** Total layout shift, input or not, since the page loaded: a change of tab is input, which CLS itself forgives. */
const SHIFT_BUDGET = 0.05;

type Box = { x: number; y: number; width: number; height: number } | null;

/** Where the frame's parts are: the navigation, the header's top edge and width, each tab row, the content's left edge. */
const frame = (page: Page) =>
  page.evaluate(() => {
    const box = (element: Element | null | undefined) => {
      if (!element) return null;

      const { x, y, width, height } = element.getBoundingClientRect();

      return width === 0 ? null : { x, y, width, height };
    };

    const header = document.querySelector("main header");
    const sections = [...document.querySelectorAll("nav[aria-label=Sections]")].find((nav) => nav.getBoundingClientRect().width > 0);
    const headerBox = box(header);

    return {
      sections: box(sections),
      // The bar's own edges, which a page's height has no say in.
      header: headerBox && { ...headerBox, height: 0 },
      // A row of tabs by where its first sits: its own width is the room it is given.
      league: box(document.querySelector("main nav[aria-label=League] > a")),
      players: box(document.querySelector("main nav[aria-label=Players] > a")),
      content: box(header?.nextElementSibling)?.x ?? null,
    };
  });

type Frame = Awaited<ReturnType<typeof frame>>;

const near = (a: number | undefined, b: number | undefined) => a === undefined || b === undefined || Math.abs(a - b) <= 1;

/** Each part present in both frames sits within a pixel in both. */
function moved(before: Frame, after: Frame): string[] {
  const off: string[] = [];

  for (const part of ["sections", "header", "league", "players"] as const) {
    const [a, b]: Box[] = [before[part], after[part]];

    if (a && b && !(["x", "y", "width", "height"] as const).every((k) => near(a[k], b[k]))) off.push(`${part}: ${JSON.stringify(a)} → ${JSON.stringify(b)}`);
  }

  if (before.content !== null && after.content !== null && !near(before.content, after.content)) off.push(`content left: ${before.content} → ${after.content}`);

  return off;
}

/** Follow a link in the `nav` labelled `name`, and every frame for a while after it against the frame before it. */
async function step(page: Page, nav: string, link: string) {
  const before = await frame(page);

  await page.locator(`nav[aria-label="${nav}"]`).filter({ visible: true }).getByRole("link", { name: link, exact: true }).click();

  const off: string[] = [];

  for (let i = 0; i < 12; i++) {
    off.push(...moved(before, await frame(page)).map((m) => `${nav} › ${link}: ${m}`));

    await page.evaluate(() => new Promise(requestAnimationFrame));
  }

  return off;
}

declare global {
  interface Window {
    /** Every layout shift since the page started, summed as each is reported. */
    shifted: number;
    /** What moved in each, and from where to where: what a failed budget says. */
    shifts: string[];
  }
}

/** Every layout shift from the page's start, summed as it happens into `window.shifted`. */
const COUNT_SHIFTS = () => {
  type Source = { node?: Node | null; previousRect: DOMRectReadOnly; currentRect: DOMRectReadOnly };

  const isShift = (entry: PerformanceEntry): entry is PerformanceEntry & { value: number; sources: Source[] } =>
    "value" in entry && typeof entry.value === "number" && "sources" in entry && Array.isArray(entry.sources);

  const named = ({ node, previousRect: from, currentRect: to }: Source) => {
    const element = node instanceof Element ? node : node?.parentElement;

    return `${location.pathname} <${element?.tagName.toLowerCase()} class="${element?.getAttribute("class") ?? ""}"> y ${from.y}→${to.y}, h ${from.height}→${to.height}`;
  };

  window.shifted = 0;

  window.shifts = [];

  new PerformanceObserver((list) => {
    for (const entry of list.getEntries())
      if (isShift(entry)) {
        window.shifted += entry.value;

        window.shifts.push(`${entry.value.toFixed(3)}: ${entry.sources.map(named).join(" | ")}`);
      }
  }).observe({ type: "layout-shift", buffered: true });
};

/** The layout shift summed so far, once the frame in flight has reported. */
const shifted = (page: Page) =>
  page.evaluate(() => new Promise<number>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve(window.shifted)))));

/** Every section, then every League tab, then Players' modes, from Today. */
const ROUTE: [string, string][] = [
  ["Sections", "Roster"],
  ["Sections", "Players"],
  ["Players", "Compare"],
  ["Players", "Free agents"],
  ["Sections", "Trades"],
  ["Sections", "League"],
  ["League", "Schedule"],
  ["League", "Activity"],
  ["League", "Fixtures"],
  ["League", "Standings"],
  ["Sections", "Today"],
];

async function tour(page: Page) {
  await serveApi(page);

  await page.addInitScript(COUNT_SHIFTS);

  await page.goto("/nfl-sleeper/L1");

  await expect(page.locator("main").getByText("Pick up Wide Nine").first()).toBeVisible();

  // Every page's code arrived, as it does in the background once a visit's first page is up.
  // Ready to draw, not only fetched: a page whose code is still being read draws its placeholder for a frame.
  await expect(page.locator("html")).toHaveAttribute("data-pages-ready", "");

  const baseline = await shifted(page);

  const off: string[] = [];

  for (const [nav, link] of ROUTE) off.push(...(await step(page, nav, link)));

  expect(off).toEqual([]);

  expect((await shifted(page)) - baseline, (await page.evaluate(() => window.shifts)).join("\n")).toBeLessThan(SHIFT_BUDGET);
}

test("changing section, League tab or Players mode at 1280px moves nothing around the page", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });

  await tour(page);
});

test.describe("with scrollbars that take room, as on Windows and Linux", () => {
  /** The rail's width where scrollbars overlay: what the page column is measured against. */
  const RAIL = 208;

  test.beforeEach(async ({ page }) => {
    await classicScrollbars(page);

    // Short enough that a roster runs past the fold and the trades page does not.
    await page.setViewportSize({ width: 1280, height: 400 });
  });

  test("a long page and a short one share their edges, and the page column keeps its full width", async ({ page }) => {
    await serveApi(page);

    await page.goto("/nfl-sleeper/L1/roster");

    await expect(page.locator("main").getByText("Wide Eight").filter({ visible: true }).first()).toBeVisible();

    const main = page.locator("main");

    const column = () =>
      main.evaluate((element: HTMLElement) => ({
        scrolls: element.scrollHeight > element.clientHeight,
        gutter: element.offsetWidth - element.clientWidth,
        width: element.offsetWidth,
      }));

    const long = { column: await column(), frame: await frame(page) };

    expect(long.column, "the roster runs past the fold and draws a scrollbar that takes room").toMatchObject({
      scrolls: true,
      gutter: SCROLLBAR,
    });

    await page.locator("nav[aria-label=Sections]").filter({ visible: true }).getByRole("link", { name: "Trades", exact: true }).click();

    await expect(page).toHaveURL(/\/trades$/);

    await expect(page.locator("main").getByText("Star QB").filter({ visible: true }).first()).toBeVisible();

    const short = { column: await column(), frame: await frame(page) };

    expect(short.column.scrolls, "the trades page fits above the fold").toBe(false);

    expect(moved(long.frame, short.frame)).toEqual([]);

    // The rail gives the scrollbar's room back: the column is as wide as where scrollbars overlay.
    expect(short.column.width - short.column.gutter).toBe(1280 - RAIL);
  });

  test("changing section, League tab or Players mode moves nothing around the page", async ({ page }) => {
    await tour(page);
  });
});

test.describe("on a phone", () => {
  const { defaultBrowserType: _, ...iPhone } = devices["iPhone 13"];

  test.use(iPhone);

  test("changing section, League tab or Players mode moves nothing around the page", async ({ page }) => {
    await tour(page);
  });
});

test("a new page opens at its top, however far down the last one was read", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 400 });

  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/roster");

  await expect(page.locator("main").getByText("Wide Eight").filter({ visible: true }).first()).toBeVisible();

  await page.locator("main").evaluate((main) => main.scrollTo({ top: 200 }));

  await page.locator("nav[aria-label=Sections]").filter({ visible: true }).getByRole("link", { name: "League", exact: true }).click();

  await expect(page.locator("main nav[aria-label=League]")).toBeVisible();

  expect(await page.locator("main").evaluate((main) => main.scrollTop)).toBe(0);
});
