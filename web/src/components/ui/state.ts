/**
 * The three things every panel does while it has nothing to show.
 *
 * They were hand-rolled per panel and drifted: one showed a spinner, one three
 * skeleton bars, one nothing at all, and each described an empty result in its
 * own words. Waiting should look the same everywhere, because it means the
 * same thing everywhere.
 */
import { Component, Mount, type View } from "@effect/ui";
import type { Html } from "@effect/ui/html";
import { Cause, Effect, Schema, Stream } from "effect";
import { AsyncResult } from "effect/reactivity";
import { ErrorNote } from "@/components/ui/error-note";
import { LoadingBar } from "@/components/ui/progress";
import { cn } from "@/lib/utils";

/**
 * Something is on its way: a loading bar at the top of where it will land.
 *
 * `lines` is roughly how many rows are coming, and holds that much room open
 * so the page does not jump when they arrive.
 */
export function Loading<M>(h: Html.H<M>, { lines = 3, class: extra }: { lines?: number; class?: string } = {}) {
  // Keyed, so the content that replaces it is drawn new in its place rather
  // than made out of its nodes: a bar reshaped into the first row of a table is
  // a box seen moving down the page as it grows.
  return h.div
    .key("loading")
    .attrs({
      class: cn("animate-fade p-5", extra),
      // Announced politely: a screen reader should hear that something is
      // coming, not have the page read out again as rows arrive.
      role: "status",
      "aria-live": "polite",
    })
    .style({ minHeight: `${lines * 3.75 + 2.5}rem` })
    .children(LoadingBar(h));
}

/**
 * The height a place had, held while what replaces it loads.
 *
 * Its last height is noted as its content settles; once it is `waiting` it
 * keeps that as its floor, set in the same commit that swaps the content for
 * a `Loading`, so no frame is drawn short and a reader scrolled down is not
 * pulled up. The floor goes in the commit the content arrives in.
 */
const HoldHeight = Mount.make(
  "HoldHeight",
  { args: { waiting: Schema.Boolean } },
  (node: HTMLElement, _args, changes) =>
    Effect.gen(function* () {
      let last = 0;

      const observer = new ResizeObserver(() => {
        if (!node.style.minHeight) last = node.offsetHeight;
      });

      yield* Effect.acquireRelease(
        Effect.sync(() => observer.observe(node)),
        () => Effect.sync(() => observer.disconnect()),
      );

      yield* Stream.runForEach(changes, ({ waiting }) =>
        Effect.sync(() => {
          node.style.minHeight = waiting && last > 0 ? `${last}px` : "";
        }),
      );
    }).pipe(Effect.as(Component.noop)),
);

/**
 * A place whose content gives way to a `Loading` while the next arrives, as a
 * drawer's tab does when it is read only once opened: held at the height it
 * had, rather than dropping to a bar's and growing back.
 */
export function Held<M>(h: Html.H<M>, { waiting }: { waiting: boolean }) {
  return h.div.attrs({ "aria-busy": waiting ? "true" : undefined }).onMount(HoldHeight({ waiting }));
}

/**
 * What a query shows before it has an answer: a loading bar while it is
 * asked, the failure if it fails, and nothing once the data is in — the caller
 * renders that.
 */
export function QueryState<M, A, E>(
  h: Html.H<M>,
  result: AsyncResult.AsyncResult<A, E>,
  { lines, class: extra }: { lines?: number; class?: string } = {},
) {
  if (AsyncResult.isInitial(result)) return Loading(h, lines === undefined ? {} : { lines });

  if (AsyncResult.isFailure(result)) return ErrorNote(h, { error: Cause.squash(result.cause), class: extra });

  return null;
}

/** Nothing to show, said once and in the same shape every time. */
export function Empty<M, C extends View.Children<M> = []>(
  h: Html.H<M>,
  { title, detail, action }: { title: string; detail?: string | undefined; action?: C },
) {
  return h.div
    .class("flex animate-rise flex-col items-start gap-3 px-5 py-10 text-left")
    .children(
      h.p.class("font-display text-[17px] font-semibold tracking-tight").children(title),
      detail && h.p.class("max-w-[60ch] text-[13.5px] leading-relaxed text-muted-foreground").children(detail),
      action,
    );
}

/**
 * A line of text inside a card where its rows would be: "Nothing to do", "No leagues this season".
 *
 * `Empty` is for a page with nothing on it; this is for one card of a page
 * that has nothing, where a headline-sized message would shout.
 */
export function CardNote<M>(h: Html.H<M>) {
  return h.p.class("px-4 py-3 text-[13px] text-muted-foreground");
}

/**
 * Work under way, said in a card header's corner: "judging…", "Thinking…".
 *
 * In the header's own type, but in sentence case: it is a status, not a label.
 */
export function Busy<M>(h: Html.H<M>) {
  return h.span.attrs({ class: "font-normal normal-case tracking-normal", role: "status" });
}
