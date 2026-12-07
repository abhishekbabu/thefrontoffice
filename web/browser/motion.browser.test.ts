import { expect, test } from "@playwright/test";
import { serveApi } from "./api";

test("a palette changes under a view transition, with nothing thrown", async ({ page }) => {
  const thrown: string[] = [];

  page.on("pageerror", (error) => thrown.push(String(error)));

  await serveApi(page);

  await page.goto("/settings");

  const started = page.evaluate(
    () =>
      new Promise<boolean>((resolve) => {
        const original = document.startViewTransition.bind(document);

        document.startViewTransition = (update) => {
          const transition = original(update);

          void transition.finished.then(() => resolve(true));

          return transition;
        };
      }),
  );

  await page.getByRole("group", { name: "Palette" }).getByRole("button", { name: /Nord/ }).click();

  expect(await started).toBe(true);

  await expect(page.locator("html")).toHaveAttribute("data-theme", "nord");

  expect(thrown).toEqual([]);
});

test("an entering page ends its animation fully shown", async ({ page }) => {
  await serveApi(page);

  await page.goto("/nfl-sleeper/L1/activity");

  const entering = page.locator("main .animate-fade").first();

  await expect(entering).toBeVisible();

  const opacity = await entering.evaluate(async (element) => {
    await Promise.all(element.getAnimations().map((animation) => animation.finished));

    return getComputedStyle(element).opacity;
  });

  expect(opacity).toBe("1");
});
