/**
 * Render the installed app's icons from the favicon, into public/icons/.
 *
 * A home screen takes PNGs, and iOS only PNGs, so the favicon's mark is drawn
 * once more on a full square ground at each size: the launcher rounds or
 * masks the corners itself, and the mark stays inside the middle half, which
 * every mask keeps. Light colors only: an icon has no dark mode.
 *
 * Usage: just web-icons (run again whenever public/favicon.svg changes)
 */
import { chromium } from "@playwright/test";
import { mkdir, readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const WEB = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const OUT = path.join(WEB, "public/icons");
const SIZES = { "apple-touch-icon.png": 180, "icon-192.png": 192, "icon-512.png": 512 };

const favicon = await readFile(path.join(WEB, "public/favicon.svg"), "utf8");
const ground = /\.ground\s*\{\s*fill:\s*([^;\s}]+)/.exec(favicon)?.[1];
const ink = /\.mark\s*\{\s*stroke:\s*([^;\s}]+)/.exec(favicon)?.[1];
const mark = /<g class="mark"[^>]*>[\s\S]*?<\/g>/.exec(favicon)?.[0];

if (!ground || !ink || !mark) throw new Error("public/favicon.svg no longer has a .ground fill, a .mark stroke and a mark group.");

// The favicon's mark spans 8–24 of its 32, the middle half, as it is: inside the circle a maskable icon keeps.
const svg = (size) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 32 32">` +
  `<rect width="32" height="32" fill="${ground}"/>` +
  `<g stroke="${ink}">${mark.replace(' class="mark"', "")}</g></svg>`;

await mkdir(OUT, { recursive: true });

const browser = await chromium.launch();

try {
  const page = await browser.newPage();

  for (const [name, size] of Object.entries(SIZES)) {
    await page.setViewportSize({ width: size, height: size });

    await page.setContent(`<body style="margin:0">${svg(size)}</body>`);

    await page.locator("svg").screenshot({ path: path.join(OUT, name), omitBackground: true });
  }
} finally {
  await browser.close();
}
