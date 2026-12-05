import { describe, expect, it } from "vitest";
import css from "@/index.css?raw";
import { manifest, themeColorTags, tokenArms } from "@/themes/install";

/** The icons in public/, by the path the page asks for them at. */
const ICONS = Object.keys(import.meta.glob("/public/icons/*.png")).map((path) => path.replace("/public", ""));

describe("installing the app", () => {
  it("colors the manifest and the chrome from the default palette's tokens", () => {
    const card = tokenArms(css, "color-card");

    expect(manifest(css).theme_color).toBe(card.light);

    expect(manifest(css).background_color).toBe(tokenArms(css, "color-background").light);

    expect(themeColorTags(css).map((t) => t.attrs.content)).toEqual([card.light, card.dark]);
  });

  it("names only icons that are in public/", () => {
    for (const icon of manifest(css).icons) expect(ICONS).toContain(icon.src);
  });

  it("refuses a token that is not a light-dark pair", () => {
    expect(() => tokenArms("--color-card: #fff;", "color-card")).toThrow("not a light-dark() pair");
  });
});
