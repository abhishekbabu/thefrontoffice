/**
 * The browser suite's `test`: Playwright's, failing any test whose page asked
 * the API for something the fixtures (`api.ts`) do not answer.
 *
 * An unanswered request is served a 404, which the app shows as an error in
 * place of a page's content, late — a layout change no test asked for, and a
 * fixture gap nobody sees. Said at the end of the test that made it, by path.
 */
import { expect, test as base, type Page } from "@playwright/test";

const unanswered = new WeakMap<Page, string[]>();

/** Note an API path the fixtures had no answer for, on the page that asked for it. */
export function missed(page: Page, path: string): void {
  unanswered.set(page, [...(unanswered.get(page) ?? []), path]);
}

export const test = base.extend<{ fixturesAnswerEverything: void }>({
  fixturesAnswerEverything: [
    async ({ page }, use) => {
      await use();

      expect(unanswered.get(page) ?? [], "API paths the browser fixtures (browser/api.ts) do not answer").toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };

/** How wide a scrollbar that takes room is, in Chromium: what `classicScrollbars` lays out. */
export const SCROLLBAR = 15;

/**
 * Scrollbars drawn at all: headless Chromium hides them by default, which no
 * visitor's browser does. `test.use` it alongside `classicScrollbars`.
 */
export const SHOWN_SCROLLBARS = { launchOptions: { ignoreDefaultArgs: ["--hide-scrollbars"] } };

/**
 * Scrollbars that take room, as Windows and Linux draw them, wherever the
 * suite runs: a styled scrollbar is laid out as one in Chromium even where the
 * system's overlay (macOS). In the page before any of its own code runs, so the
 * app measures them as a visitor's browser would.
 */
export async function classicScrollbars(page: Page): Promise<void> {
  await page.addInitScript((width) => {
    new MutationObserver((_, observer) => {
      if (!document.head) return;

      observer.disconnect();

      const style = document.createElement("style");

      style.textContent = `::-webkit-scrollbar { width: ${width}px; height: ${width}px; }`;

      document.head.append(style);
    }).observe(document, { childList: true, subtree: true });
  }, SCROLLBAR);
}
