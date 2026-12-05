/**
 * The real-browser suite: the built app in Chromium, for what only a browser
 * does — the top layer, focus, `inert`, view transitions and CSS animations.
 *
 * Playwright against `vite preview` rather than Vitest's browser mode: it is
 * the bundle that ships, booted by its own entry module, so the drawers, the
 * Router and the theme scripts run as a user meets them. Every `/api` request
 * is answered in the browser from fixtures (`api.ts`) and anything off the
 * machine is refused, so it needs no backend, network or credentials.
 * Run with `just test-web-browser`, which builds first.
 */
import { defineConfig, devices } from "@playwright/test";

const PORT = 8037;

export default defineConfig({
  testDir: ".",
  testMatch: "*.browser.test.ts",
  timeout: 15_000,
  reporter: "list",
  // Service workers blocked but where a test allows them: a worker fetches outside
  // `page.route`, which would let a request past the fixtures.
  use: { ...devices["Desktop Chrome"], baseURL: `http://127.0.0.1:${PORT}`, serviceWorkers: "block" },
  webServer: {
    command: `pnpm exec vite preview --host 127.0.0.1 --port ${PORT} --strictPort`,
    cwd: "..",
    url: `http://127.0.0.1:${PORT}`,
    reuseExistingServer: false,
  },
});
