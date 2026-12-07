/**
 * Checks more than one browser test holds a page to: shared here rather than
 * written again in each.
 */
import type { Page } from "@playwright/test";

/**
 * The controls in `scope` a finger cannot reliably hit: under 44px either way. A control's
 * target is its box together with an absolutely placed `::after` drawn to take the tap,
 * whether a margin around it or a whole card it stretches over.
 * A `Hint` is text that explains itself, not a control, and is exempt as inline text is.
 */
export const smallTargets = (page: Page, scope: string) =>
  page.evaluate((selector) => {
    const small: string[] = [];
    const controls = `:is(a[href], button, input, select, textarea, summary, [role="tab"], [role="switch"], [tabindex="0"]):not([data-hint])`;

    for (const element of document.querySelectorAll(`${selector} ${controls}`)) {
      if (!(element instanceof HTMLElement)) continue;

      const box = element.getBoundingClientRect();

      if (box.width === 0) continue;

      // Folded inside a closed <details> it is not on screen to tap; its summary is.
      const shut = element.closest("details:not([open])");

      if (shut && element.parentElement !== shut) continue;

      const after = getComputedStyle(element, "::after");
      const holder = getComputedStyle(element).position === "static" ? element.offsetParent : element;
      const inset = { top: parseFloat(after.top), right: parseFloat(after.right), bottom: parseFloat(after.bottom), left: parseFloat(after.left) };
      const stretched = after.position === "absolute" && holder !== null && !Object.values(inset).some(Number.isNaN);
      const at = stretched ? holder.getBoundingClientRect() : box;

      // The `::after`'s own box: its positioned holder's, moved in (or, negative, out) by its insets.
      const drawn = stretched
        ? { top: at.top + inset.top, right: at.right - inset.right, bottom: at.bottom - inset.bottom, left: at.left + inset.left }
        : box;

      // Rounded: a 44px row laid out on fractional pixels measures a hair under.
      const width = Math.round(Math.max(box.right, drawn.right) - Math.min(box.left, drawn.left));
      const height = Math.round(Math.max(box.bottom, drawn.bottom) - Math.min(box.top, drawn.top));

      if (width < 44 || height < 44) small.push(`${element.textContent?.trim() || element.getAttribute("aria-label")}: ${width}x${height}`);
    }

    return small;
  }, scope);
