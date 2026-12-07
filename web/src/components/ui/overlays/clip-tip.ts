/**
 * Text cut short says itself whole: anything the page draws with `truncate`
 * (or a line clamp) shows its full text in a tooltip on hover and focus, once
 * it is actually cut — with nothing for the page to wire.
 *
 * Every cut name, team and reason had to remember its own `Hint`, and most did
 * not: a name in a narrow column read "Jacory Croskey-Me…" with no way to read
 * the rest. One listener for the whole app instead, which finds the cut text
 * under the pointer or in the focused control and places one tooltip, drawn
 * as `Tip` draws its own, inside the screen.
 *
 * Text already inside a `Tip`'s trigger is left to that tooltip, which says
 * more than the text does. A touch has no hover: a tap on cut text says it,
 * unless the text is a control, whose tap is its own.
 */
import { Component, Mount } from "@effect/ui";
import type { Html } from "@effect/ui/html";
import { Effect } from "effect";
import { TIP_SURFACE } from "@/components/ui/overlays/tooltip";
import { cn } from "@/lib/utils";

/** Kept between the tooltip and the screen's edge, and between it and the text, as `Tip` keeps them. */
export const EDGE_MARGIN = 8;
const GAP = 6;

/** What a tap already does something on: a control, or a row that opens. */
const PRESSABLE = "a, button, input, select, textarea, label, summary, [role=button], [tabindex]";

/** How far up from what the pointer is on the cut text may sit: a name inside its cell's link and span. */
const DEPTH = 4;

type Box = { readonly left: number; readonly top: number; readonly right: number; readonly bottom: number };

type Size = { readonly width: number; readonly height: number };

type Point = { readonly left: number; readonly top: number };

/**
 * Where the tooltip goes: under its text, or over it where the screen ends
 * first, and slid along to stay inside the screen's edges either way.
 */
export function place(anchor: Box, tip: Size, screen: Size): Point {
  const below = anchor.bottom + GAP;
  const above = anchor.top - GAP - tip.height;
  const top = below + tip.height <= screen.height - EDGE_MARGIN || above < EDGE_MARGIN ? below : above;
  const left = Math.min(Math.max(anchor.left, EDGE_MARGIN), screen.width - EDGE_MARGIN - tip.width);

  return { left: Math.max(left, EDGE_MARGIN), top: Math.max(Math.min(top, screen.height - EDGE_MARGIN - tip.height), EDGE_MARGIN) };
}

/** Whether `element` is cut short: an ellipsis with text past it, or a line clamp with lines below it. */
export function isClipped(element: Element): boolean {
  if (!(element instanceof HTMLElement)) return false;

  const style = getComputedStyle(element);

  if (style.textOverflow === "ellipsis" && element.scrollWidth > element.clientWidth) return true;

  return style.webkitLineClamp !== "" && style.webkitLineClamp !== "none" && element.scrollHeight > element.clientHeight;
}

/** The cut text at `target` or a few levels above it, unless a tooltip of its own already explains it. */
export function clippedAt(target: EventTarget | null): HTMLElement | null {
  let element = target instanceof Element ? target : null;

  for (let i = 0; element && i < DEPTH; i++, element = element.parentElement) {
    if (element.closest("[data-tooltip-trigger], [data-tip]")) return null;

    if (element instanceof HTMLElement && isClipped(element)) return element;
  }

  return null;
}

/** The cut text inside a focused control: its own, or the first of its descendants'. */
function clippedWithin(target: EventTarget | null): HTMLElement | null {
  if (!(target instanceof HTMLElement) || target.closest("[data-tooltip-trigger]")) return null;

  if (isClipped(target)) return target;

  return [...target.querySelectorAll<HTMLElement>("*")].find(isClipped) ?? null;
}

/** The text the tooltip says: the element's own, its spacing collapsed. */
const fullText = (element: HTMLElement) => (element.textContent ?? "").replace(/\s+/g, " ").trim();

const WatchClipped = Mount.make("WatchClipped", {}, (tip: HTMLElement) =>
  Effect.gen(function* () {
    let anchor: HTMLElement | null = null;

    const hide = () => {
      anchor = null;

      if (tip.matches(":popover-open")) tip.hidePopover();
    };

    const show = (element: HTMLElement) => {
      const text = fullText(element);

      if (!text) return hide();

      anchor = element;

      tip.textContent = text;

      if (!tip.matches(":popover-open")) tip.showPopover();

      const { left, top } = place(
        element.getBoundingClientRect(),
        { width: tip.offsetWidth, height: tip.offsetHeight },
        { width: document.documentElement.clientWidth, height: document.documentElement.clientHeight },
      );

      tip.style.left = `${left}px`;

      tip.style.top = `${top}px`;
    };

    const over = (event: PointerEvent) => {
      if (event.pointerType === "touch") return;

      const element = clippedAt(event.target);

      if (element === anchor) return;

      if (element) show(element);
      else hide();
    };

    // A tap on cut text that does nothing else says it whole, until the next tap; one on a control is the control's.
    const press = (event: PointerEvent) => {
      const target = event.target instanceof Element ? event.target : null;
      const element = event.pointerType === "touch" && target && !target.closest(PRESSABLE) ? clippedAt(target) : null;

      if (element && element !== anchor) show(element);
      else hide();
    };

    const focus = (event: FocusEvent) => {
      const element = clippedWithin(event.target);

      if (element) show(element);
      else hide();
    };

    const key = (event: KeyboardEvent) => {
      if (event.key === "Escape") hide();
    };

    const options = { capture: true, passive: true };

    yield* Effect.acquireRelease(
      Effect.sync(() => {
        document.addEventListener("pointerover", over, options);

        document.addEventListener("focusin", focus, options);

        document.addEventListener("focusout", hide, options);

        document.addEventListener("pointerdown", press, options);

        document.addEventListener("scroll", hide, options);

        document.addEventListener("keydown", key, options);
      }),
      () =>
        Effect.sync(() => {
          document.removeEventListener("pointerover", over, options);

          document.removeEventListener("focusin", focus, options);

          document.removeEventListener("focusout", hide, options);

          document.removeEventListener("pointerdown", press, options);

          document.removeEventListener("scroll", hide, options);

          document.removeEventListener("keydown", key, options);
        }),
    );

    yield* Effect.never;
  }).pipe(Effect.as(Component.noop)),
);

/**
 * The one tooltip for cut text, drawn once beside the page. In the top layer,
 * so no card's `overflow-hidden` or a sticky cell's stacking cuts it off; out
 * of the accessibility tree, since a screen reader already hears the whole text.
 */
export function ClipTips<M>(h: Html.H<M>) {
  return h.div
    .attrs({
      popover: "manual",
      "aria-hidden": "true",
      "data-clip-tip": "",
      class: cn(TIP_SURFACE, "pointer-events-none fixed inset-auto m-0"),
    })
    .onMount(WatchClipped());
}
