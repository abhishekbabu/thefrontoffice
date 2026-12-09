import { defineConfig, loadEnv, type Plugin } from "vite";
import tailwindcss from "@tailwindcss/vite";
import { fileURLToPath, URL } from "node:url";
import { readFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { manifest, themeColorTags } from "./src/themes/install";
import { prePaintScript } from "./src/themes/prepaint";

/** The theme applied before first paint, written into the page from the registry (`src/themes/prepaint.ts`). */
const prePaint = (): Plugin => ({
  name: "pre-paint",
  transformIndexHtml: () => [{ tag: "script", children: prePaintScript(), injectTo: "head" }],
});

/**
 * Installing the app: the manifest, and the browser chrome's color before the
 * app runs, both from the default palette's tokens (`src/themes/install.ts`).
 */
const installable = (): Plugin => {
  const tokens = () => readFileSync(fileURLToPath(new URL("./src/index.css", import.meta.url)), "utf8");

  return {
    name: "installable",
    transformIndexHtml: () => themeColorTags(tokens()),
    generateBundle() {
      this.emitFile({ type: "asset", fileName: "manifest.webmanifest", source: JSON.stringify(manifest(tokens()), null, 2) });
    },
  };
};

// 168: the framework, its Router and query cache, and the shell. Every page,
// Settings, the landing page and the assistant load in chunks of their own.
// Raised from 150 for the ui-kit snapshot that made modals inert and fixed
// their scroll lock (Effect-TS/ui#642), about 5 kB the tooltips bring along;
// then from 155 for headroom, since the shell sat at the limit and new
// features were bending to fit it (an icon swapped for an existing one). Then
// to 168 for the API client: it loads on the first call (`lib/client.ts`), but
// shares `effect`'s Schema module with the shell, so what of Schema it uses
// (about 9 kB) loads with the first paint.
const BUDGET_KB = 168;

/**
 * Fail the build when what the first paint loads grows past what this app can justify.
 *
 * Everything index.html loads before anything renders — the entry script and
 * every chunk it preloads — is time the page is blank. A budget catches the
 * dependency added for one small thing that brings a library with it, which is
 * invisible in review and shows up months later as "the app got slow".
 * Raise BUDGET_KB deliberately, with the reason in the commit.
 */
const bundleBudget = (): Plugin => ({
  name: "bundle-budget",
  apply: "build",
  writeBundle(_, bundle) {
    const html = Object.values(bundle).find((file) => file.fileName === "index.html");
    const page = html?.type === "asset" ? String(html.source) : "";
    const firstPaint = new Set([...page.matchAll(/(?:src|href)="\/(assets\/[^"]+\.js)"/g)].map((m) => m[1]));
    const kb = (code: string) => gzipSync(code).length / 1024;
    let first = 0;
    let deferred = 0;

    for (const file of Object.values(bundle)) {
      if (file.type !== "chunk") continue;

      if (firstPaint.has(file.fileName)) first += kb(file.code);
      else deferred += kb(file.code);
    }

    if (![...firstPaint].some((f) => f.startsWith("assets/index-"))) this.error("No entry bundle found in index.html.");

    this.info(`first paint ${first.toFixed(1)} kB gzip across ${firstPaint.size} files (budget ${BUDGET_KB}); deferred ${deferred.toFixed(1)} kB`);

    if (first > BUDGET_KB)
      this.error(`Over budget by ${(first - BUDGET_KB).toFixed(1)} kB: defer it behind a dynamic import, or raise BUDGET_KB with the reason.`);
  },
});

/** `FO_GATEWAY_PORT` from the environment or the repo's `.env`, as the gateway reads it; 8100 when unset. */
const apiPort = (mode: string): string => loadEnv(mode, fileURLToPath(new URL("..", import.meta.url)), "").FO_GATEWAY_PORT || "8100";

export default defineConfig(({ mode }) => ({
  plugins: [tailwindcss(), prePaint(), installable(), bundleBudget()],
  // The service worker is an entry of its own, at the root so its scope is the
  // whole app, and under a fixed name so a registered worker finds its update.
  build: {
    rolldownOptions: {
      input: { index: "index.html", sw: "src/sw/worker.ts" },
      output: { entryFileNames: (chunk) => (chunk.name === "sw" ? "sw.js" : "assets/[name]-[hash].js") },
    },
  },
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: {
    // The dev server owns the page; anything under /api is the gateway (`just gateway`),
    // which serves the contract and passes the rest to the Python app (`just api`).
    // Same-origin in production, where the server serves dist/ itself.
    proxy: { "/api": { target: `http://127.0.0.1:${apiPort(mode)}`, changeOrigin: true } },
  },
  // themes.css, and index.css as text, are read by tests of their own; every other stylesheet
  // stays out of the suite, which renders no styles.
  // `browser/` is the real-browser suite, which Playwright runs (`just test-web-browser`).
  test: { environment: "happy-dom", globals: true, css: { include: [/themes\.css/, /index\.css\?raw$/] }, exclude: ["browser/**", "node_modules/**"] },
}));
