import { expect, test } from "./suite";
import { serveApi } from "./api";
import { FREE_AGENTS } from "./pages";

// A tablet's width: wide enough that a table keeps its columns rather than stacking each row (a phone does,
// under its name), narrow enough that a category league's sixteen columns scroll sideways inside the card.
test.use({ viewport: { width: 800, height: 900 } });

const STATS = Array.from({ length: 16 }, (_, i) => [`Stat ${i + 1}`, i * 3.7] as const);

/** The wire with sixteen stat columns beside each name, figures as a category league's are: more than a tablet's width holds, and none folds. */
const WIDE = {
  ...FREE_AGENTS,
  players: FREE_AGENTS.players.map((card) => ({
    ...card,
    columns: { ...card.columns, ...Object.fromEntries(STATS.map(([stat, value]) => [stat, value.toFixed(1)])) },
    values: { ...card.values, ...Object.fromEntries(STATS) },
  })),
};

test("a player's name stays pinned while a wide table's stats scroll sideways", async ({ page }) => {
  await serveApi(page);

  await page.route(
    (url) => url.pathname.endsWith("/free-agents"),
    (route) => route.fulfill({ json: WIDE }),
  );

  await page.goto("/nfl-sleeper/L1/players");

  const table = page.locator("main table[data-stack]").first();
  const name = table.locator("tbody tr").first().locator("td").first();

  await expect(name).toContainText("Wide Nine");

  const scroller = table.locator("xpath=..");

  expect(await scroller.evaluate((element) => element.scrollWidth - element.clientWidth)).toBeGreaterThan(0);

  const before = await name.boundingBox();

  await scroller.evaluate((element) => element.scrollTo({ left: element.scrollWidth }));

  await expect(table.getByRole("button", { name: /Sort by Stat 16/ })).toBeInViewport();

  expect((await name.boundingBox())?.x).toBe(before?.x);

  await expect(name).toBeInViewport({ ratio: 1 });
});
