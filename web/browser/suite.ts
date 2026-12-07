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
