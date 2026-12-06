/**
 * How Settings says a platform read from the browser is being read, and how
 * to set up the way chosen: the status in its card's corner, and the steps
 * under its rows. Every word about the platform is the server's
 * (`CaptureStatus.methods`), so a second platform needs nothing here.
 */
import { Component, Mount } from "@effect/ui";
import type { Html } from "@effect/ui/html";
import { Effect, Schema } from "effect";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/controls/button";
import { RemedyAction } from "@/components/ui/error-note";
import { Disclosure } from "@/components/ui/overlays/disclosure";
import { bookmarklet } from "@/lib/bookmarklet";
import { moment } from "@/lib/times";
import type { Variant } from "@/lib/tone";
import type { CaptureStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

type SyncMethod = CaptureStatus["methods"][number];

/** A line of status and the tone that finds it. */
type Readout = { text: string; variant: Variant };

const capitalized = (text: string) => text.charAt(0).toUpperCase() + text.slice(1);

/**
 * How reading the platform is going, said in the header's corner: in words, with the tone only to find it.
 *
 * Leads with how many leagues were read, once any were — "5 leagues · last
 * fetched 02:07 AM" — rather than listing them on a line of their own.
 */
export function syncState(status: CaptureStatus): Readout {
  const { session, leagues } = status;

  const read = (when: string) =>
    leagues.length ? `${leagues.length} league${leagues.length === 1 ? "" : "s"} · ${when}` : capitalized(when);

  if (session) {
    if (session.expired) return { text: "Session expired", variant: "warn" };

    return session.fetched_at
      ? { text: read(`last fetched ${moment(session.fetched_at)}`), variant: "ok" }
      : { text: "Not fetched yet", variant: "muted" };
  }

  if (status.active) {
    return status.synced_at
      ? { text: read(`last synced ${moment(status.synced_at)}`), variant: "ok" }
      : { text: "Never synced", variant: "muted" };
  }

  const current = status.methods.find((method) => method.mode === status.mode);

  return { text: `Reading ${current?.title ?? status.mode}`, variant: "muted" };
}

export function SyncState<M>(h: Html.H<M>, status: CaptureStatus) {
  const { text, variant } = syncState(status);

  return Badge(h, { variant, appearance: "status", class: "normal-case tracking-normal" }).children(text);
}

/**
 * Sets the bookmark's link on the element itself: the view's renderer refuses
 * a `javascript:` href, which is the only kind a bookmark can run. `app` is
 * the origin it is served from, so the bookmark calls back the same app.
 */
export const SetBookmark = Mount.make("SetBookmark", { args: { app: Schema.String } }, (node: HTMLAnchorElement, { app }) =>
  Effect.sync(() => node.setAttribute("href", bookmarklet(app))).pipe(Effect.as(Component.noop)),
);

/** A step, with each `backticked` span set as text to find or type. */
function Step<M>(h: Html.H<M>, step: string) {
  return h.li.key(step).children(
    step.split("`").map((part, at) => (at % 2 === 1 ? h.code.key(`${at}`).class("font-mono text-[12px]").children(part) : part)),
  );
}

/** Whether a way has anything to set up beyond its group's note. */
const hasSetup = (method: SyncMethod) => method.steps.length > 0 || method.bookmark !== "" || method.renew !== "";

/**
 * How to set up one way of reading the platform: what is wrong with it, the
 * control that fixes it, and the steps by hand. Shown only while it is the
 * way chosen; open while it is the way in use and not yet working.
 *
 * Clicking a bookmark here does nothing — it runs on the platform's page,
 * after being dragged away.
 */
function HowTo<M>(h: Html.H<M>, method: SyncMethod, platform: string, chosen: boolean) {
  return Disclosure(h, {
    summary: [method.title],
    open: method.unfinished,
    class: cn(!chosen && "hidden"),
    children: [
      h.div.class("flex flex-col items-start gap-2 px-4 pb-4 text-[13px] leading-relaxed text-muted-foreground").children(
        method.problem && h.p.class("text-foreground").children(method.problem),
        method.note && h.p(method.note),
        method.renew &&
          RemedyAction(h, {
            key: `renew-${method.mode}`,
            props: { remedy: { action: "renew", label: method.renew, platform, url: "", command: "" } },
          }),
        method.bookmark &&
          h.a
            .attrs({ draggable: "true", class: buttonVariants({ variant: "secondary", size: "sm" }) })
            .on("click", () => undefined, { preventDefault: "always" })
            .onMount(SetBookmark({ app: window.location.origin }))
            .children(method.bookmark),
        method.lead && h.p(method.lead),
        method.steps.length > 0 && h.ol.class("max-w-[70ch] list-decimal pl-5").children(method.steps.map((step) => Step(h, step))),
      ),
    ],
  }).key(method.mode);
}

/** How to set up each way the platform can be read that needs any, the way `mode` names shown. */
export function SyncHowTo<M>(h: Html.H<M>, status: CaptureStatus, platform: string, mode: string) {
  return h.div.class("contents").children(
    status.methods.filter(hasSetup).map((method) => HowTo(h, method, platform, method.mode === mode)),
  );
}
