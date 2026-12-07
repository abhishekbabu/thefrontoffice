/**
 * A data table fits a laptop by itself (`components/ui/fit/columns.ts`): the
 * roster with its category columns shown, and the wire, at 1280px beside the
 * rail, neither scrolling nor scrolling the page; no figure or chip cut; and
 * its columns held where they are when a sort reorders the rows.
 */
import type { Page } from "@playwright/test";
import { expect, test } from "./suite";
import { serveApi } from "./api";

test.use({ viewport: { width: 1280, height: 800 } });

/** What would make the shown table wrong: a scroll of its own or the page's, a folded category, a cut figure or chip. */
const faults = (page: Page) =>
  page.locator("main table").first().evaluate((table: HTMLTableElement) => {
    const scroller = table.parentElement!;
    const root = document.documentElement;
    const shown = (cell: Element) => getComputedStyle(cell).display !== "none";

    const headings = [...table.tHead!.rows[0]!.cells];

    const cut = [...table.tBodies[0]!.rows].flatMap((row) =>
      [...row.cells].flatMap((cell, i) => {
        if (!shown(cell)) return [];

        // A figure (right-aligned) or a chip: never narrower than its content.
        const figure = headings[i]?.hasAttribute("data-numeric") && cell.scrollWidth > cell.clientWidth ? [`${cell.textContent}`] : [];

        const chips = [...cell.querySelectorAll<HTMLElement>(".rounded-full, .rounded-sm")].flatMap((chip) =>
          chip.offsetParent !== null && chip.scrollWidth > chip.clientWidth ? [`${chip.textContent}`] : [],
        );

        // Nor runs past its cell into the next.
        const past = cell.lastElementChild && cell.lastElementChild.getBoundingClientRect().right > cell.getBoundingClientRect().right + 1 ? [`${cell.textContent} runs past its cell`] : [];

        return [...figure, ...chips, ...past];
      }),
    );

    return {
      scrolls: scroller.scrollWidth - scroller.clientWidth,
      page: root.scrollWidth - root.clientWidth,
      hidden: headings.flatMap((cell) => (shown(cell) ? [] : [cell.textContent])),
      cut,
    };
  });

test("the roster fits a 1280px laptop with its category columns shown", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/roster");

  await page.getByRole("button", { name: "Stats", exact: true }).click();

  const table = page.locator("main table").first();

  await expect(table.locator("th").filter({ hasText: "3PTM" })).toBeVisible();

  const found = await faults(page);

  expect(found.scrolls).toBeLessThanOrEqual(0);

  expect(found.page).toBe(0);

  expect(found.cut).toEqual([]);

  // Whatever folded to make room, no category did.
  for (const category of ["FG%", "FT%", "3PTM", "PTS", "REB", "AST", "ST", "BLK", "TO"]) expect(found.hidden).not.toContain(category);
});

test("the wire fits a 1280px laptop", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/players");

  await expect(page.locator("main table").first()).toBeVisible();

  const found = await faults(page);

  expect(found.scrolls).toBeLessThanOrEqual(0);

  expect(found.page).toBe(0);

  expect(found.cut).toEqual([]);
});

test("a folded column's values are said beside the name", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/roster");

  await page.getByRole("button", { name: "Stats", exact: true }).click();

  const table = page.locator("main table").first();

  await expect(table).toHaveAttribute("data-folding", "");

  const note = table.locator("tbody tr").first().locator("[data-fold-note] button");

  await expect(note).toBeVisible();

  // Its name says the folded values, e.g. "More: Team OKC · Slot Util".
  await expect(note).toHaveAccessibleName(/^More: .*Team OKC/);
});

test("sorting reorders the rows and moves no column", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/roster");

  const table = page.locator("main table").first();

  await expect(table).toBeVisible();

  const edges = () => table.evaluate((element: HTMLTableElement) => [...element.tHead!.rows[0]!.cells].map((cell) => Math.round(cell.getBoundingClientRect().left)));

  const before = await edges();

  await table.getByRole("button", { name: /Sort by Value/ }).click();

  await expect(table.getByRole("button", { name: /Sort by Value, lowest first/ })).toBeVisible();

  expect(await edges()).toEqual(before);
});

for (const mode of ["light", "dark"] as const)
  test(`a table scroller's shade covers, and a pinned cell, paint the surface they sit on, in ${mode}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme: mode });

    await serveApi(page);

    await page.goto("/nfl-sleeper/L1/roster");

    await expect(page.locator("main table").first()).toBeVisible();

    // A scroller with a pinned cell, on the plain page and on a card: what each paints against what is under it.
    const painted = await page.locator("main").evaluate((main: HTMLElement) => {
      const scroller = (ground: HTMLElement) => {
        const wrap = document.createElement("div");
        const cell = document.createElement("span");

        wrap.dataset.scrollX = "";

        cell.className = "sticky bg-(--surface)";

        wrap.append(cell);

        ground.append(wrap);

        return {
          covers: getComputedStyle(wrap).backgroundImage,
          cell: getComputedStyle(cell).backgroundColor,
          ground: getComputedStyle(ground === main ? document.body : ground).backgroundColor,
        };
      };

      const card = document.createElement("div");

      card.className = "bg-card";

      main.append(card);

      return { page: scroller(main), card: scroller(card) };
    });

    for (const { covers, cell, ground } of Object.values(painted)) {
      expect(covers).toContain(ground);

      expect(cell).toBe(ground);
    }

    // And the two differ, or the test proves nothing.
    expect(painted.page.ground).not.toBe(painted.card.ground);
  });
