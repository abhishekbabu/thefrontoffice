import { expect, test } from "@playwright/test";
import { Schema } from "effect";
import { serveApi } from "./api";

test.use({ serviceWorkers: "allow" });

/** What this test reads of the manifest. */
const Manifest = Schema.Struct({
  start_url: Schema.String,
  display: Schema.String,
  icons: Schema.Array(Schema.Struct({ src: Schema.String })),
});

/** Every path the service worker has kept. */
const kept = (page: import("@playwright/test").Page) =>
  page.evaluate(async () => {
    const paths: string[] = [];

    for (const name of await caches.keys()) {
      const cache = await caches.open(name);

      for (const request of await cache.keys()) paths.push(new URL(request.url).pathname);
    }

    return paths;
  });

test("installs with a manifest and icons, keeps the shell but no API answer, and opens offline", async ({ page, context }) => {
  await serveApi(page);

  const manifest = Schema.decodeUnknownSync(Manifest)(await (await page.request.get("/manifest.webmanifest")).json());

  expect(manifest).toMatchObject({ start_url: "/", display: "standalone" });

  for (const icon of manifest.icons) {
    const response = await page.request.get(icon.src);

    expect(response.headers()["content-type"]).toBe("image/png");
  }

  await page.goto("/nfl-sleeper/L1/activity");

  await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller !== null)).toBe(true);

  // Once more under the worker, so the page's own files pass through it.
  await page.reload();

  await expect(page.getByText("Sunday Money").first()).toBeVisible();

  const paths = await kept(page);

  expect(paths).toContain("/");

  expect(paths.some((path) => path.startsWith("/assets/"))).toBe(true);

  expect(paths.filter((path) => path.startsWith("/api/"))).toEqual([]);

  // The browser's chrome takes one color, the page's own, once the app has started.
  await expect(page.locator('meta[name="theme-color"]')).toHaveCount(1);

  await context.setOffline(true);

  await page.reload();

  await expect(page.locator("#root nav").first()).toBeVisible();
});
