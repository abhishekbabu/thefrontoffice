import { describe, expect, it } from "@effect/vitest";
import { clippedAt, EDGE_MARGIN, isClipped, place } from "@/components/ui/overlays/clip-tip";

const SCREEN = { width: 390, height: 800 };

/** A span cut short or not: `scrollWidth` past `clientWidth` is what the browser reports for cut text. */
function text(cut: boolean, style = "text-overflow: ellipsis; overflow: hidden; white-space: nowrap") {
  const span = document.createElement("span");

  span.setAttribute("style", style);

  span.textContent = "Jacory Croskey-Merritt";

  Object.defineProperty(span, "clientWidth", { value: 80 });

  Object.defineProperty(span, "scrollWidth", { value: cut ? 160 : 80 });

  document.body.append(span);

  return span;
}

describe("where the cut text's tooltip goes", () => {
  it("sits under the text, from its left edge", () => {
    expect(place({ left: 40, top: 100, right: 120, bottom: 120 }, { width: 100, height: 30 }, SCREEN)).toEqual({ left: 40, top: 126 });
  });

  it("goes over the text where the screen ends below it", () => {
    expect(place({ left: 40, top: 760, right: 120, bottom: 780 }, { width: 100, height: 30 }, SCREEN).top).toBe(724);
  });

  it("slides left to keep its margin from the right edge", () => {
    expect(place({ left: 350, top: 100, right: 390, bottom: 120 }, { width: 200, height: 30 }, SCREEN).left).toBe(
      SCREEN.width - EDGE_MARGIN - 200,
    );
  });

  it("keeps its margin from the left edge, even for text that starts off screen", () => {
    expect(place({ left: -20, top: 100, right: 40, bottom: 120 }, { width: 100, height: 30 }, SCREEN).left).toBe(EDGE_MARGIN);
  });
});

describe("which text is cut short", () => {
  it("is text with an ellipsis and more past it", () => {
    expect(isClipped(text(true))).toBe(true);
  });

  it("is not text that fits, nor text that only hides its overflow", () => {
    expect(isClipped(text(false))).toBe(false);

    expect(isClipped(text(true, "overflow: hidden"))).toBe(false);
  });

  it("is found from what the pointer is on inside it", () => {
    const cut = text(true);
    const inner = document.createElement("b");

    cut.append(inner);

    expect(clippedAt(inner)).toBe(cut);
  });

  it("is left to the tooltip of a control it sits in", () => {
    const trigger = document.createElement("button");

    trigger.setAttribute("data-tooltip-trigger", "");

    const cut = text(true);

    trigger.append(cut);

    document.body.append(trigger);

    expect(clippedAt(cut)).toBeNull();
  });
});
