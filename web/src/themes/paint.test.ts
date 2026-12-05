import { describe, expect, it } from "vitest";
import { DEFAULT_PALETTE } from "@/themes/registry";
import { applyPalette, paintThemeColor } from "@/themes/paint";

describe("applying a palette", () => {
  it("clears the attribute for the default rather than stamping it", () => {
    // The default lives in @theme, so an attribute for it would select a block
    // that does not exist and quietly do nothing.
    applyPalette("floodlight");

    expect(document.documentElement.getAttribute("data-theme")).toBe("floodlight");

    applyPalette(DEFAULT_PALETTE);

    expect(document.documentElement.hasAttribute("data-theme")).toBe(false);
  });
});

describe("painting the browser's chrome", () => {
  it("leaves one theme color, for every mode, in place of the head's one per system mode", () => {
    for (const media of ["(prefers-color-scheme: light)", "(prefers-color-scheme: dark)"]) {
      const tag = document.createElement("meta");

      tag.name = "theme-color";

      tag.media = media;

      document.head.append(tag);
    }

    paintThemeColor();

    const tags = document.head.querySelectorAll('meta[name="theme-color"]');

    expect(tags).toHaveLength(1);

    expect(tags[0]?.hasAttribute("media")).toBe(false);

    expect(tags[0]?.hasAttribute("content")).toBe(true);
  });
});
