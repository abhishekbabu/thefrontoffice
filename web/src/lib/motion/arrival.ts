/**
 * A page arriving in the shell without the shell moving.
 *
 * Changing section or tab replaces the page, never the frame around it, so
 * nothing here moves a box: the page fades in place (`animate-fade`), and the
 * column it scrolls in starts again at its top.
 */
import { Component, Mount } from "@effect/ui";
import { Effect } from "effect";

/** How a new page comes in: a fade alone, which moves nothing a reader is looking at. */
export const ARRIVING = "animate-fade";

/**
 * The scrolling column back at its top as a new page mounts in it: a page
 * opened halfway down the last one's scroll reads as a jump to somewhere in
 * the middle of it. Every new page, the same way, so it is never a surprise.
 */
export const AtTop = Mount.make("AtTop", {}, (page: HTMLElement) =>
  Effect.sync(() => page.closest("main")?.scrollTo({ top: 0 })).pipe(Effect.as(Component.noop)),
);
