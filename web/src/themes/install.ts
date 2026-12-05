/**
 * What the app installs as: its web app manifest and the browser chrome's
 * color, read from the default palette's tokens in `index.css` rather than
 * typed out a second time, so a palette change reaches the home screen too.
 *
 * Imports nothing: `vite.config.ts` loads this module, which runs before
 * the app's `@/` alias exists.
 */

/** A token's value in each mode. */
type Arms = { light: string; dark: string };

/** A token's two arms, `light-dark(light, dark)`, as `index.css` declares it under `@theme`. */
export function tokenArms(css: string, token: string): Arms {
  const found = new RegExp(`--${token}:\\s*light-dark\\(\\s*([^,]+?)\\s*,\\s*([^)]+?)\\s*\\)`).exec(css);

  if (!found?.[1] || !found[2]) throw new Error(`--${token} is not a light-dark() pair in index.css.`);

  return { light: found[1], dark: found[2] };
}

/**
 * The browser chrome's color before the app runs: the top bar's ground
 * (`--color-card`) in each mode. The app repaints it to the chosen palette
 * and mode once it starts (`paintThemeColor`).
 */
export function themeColorTags(css: string) {
  const card = tokenArms(css, "color-card");

  return (["light", "dark"] as const).map((mode) => ({
    tag: "meta",
    attrs: { name: "theme-color", media: `(prefers-color-scheme: ${mode})`, content: card[mode] },
    injectTo: "head" as const,
  }));
}

/** The icons `scripts/icons.mjs` renders into `public/icons/` from the favicon, each square on a full ground. */
const ICONS = [
  { src: "/icons/icon-192.png", sizes: "192x192", type: "image/png", purpose: "any" },
  { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "any" },
  // The mark sits inside the middle 60%, clear of any mask a launcher cuts.
  { src: "/icons/icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" },
];

/** The web app manifest: installs standalone, on the default palette's light ground. */
export function manifest(css: string) {
  return {
    name: "The Front Office",
    short_name: "Front Office",
    start_url: "/",
    scope: "/",
    display: "standalone",
    background_color: tokenArms(css, "color-background").light,
    theme_color: tokenArms(css, "color-card").light,
    icons: ICONS,
  };
}
