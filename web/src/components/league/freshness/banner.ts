/**
 * The line above every league page saying how current it is: when the platform
 * last said what the page shows, how much of it is stale, and the one thing to
 * do about it.
 *
 * Read off the server's `Freshness` alone: the state it names decides the
 * words and the action, never which competition or platform this is.
 */
import { Html } from "@effect/ui/html";
import { Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { SyncNow } from "@/components/league/freshness/sync-now";
import { Refresh } from "@/components/league/page-header";
import { Badge } from "@/components/ui/badge";
import { RemedyAction } from "@/components/ui/error-note";
import { type Freshness, GetFreshness } from "@/lib/queries/freshness";
import { ago } from "@/lib/times";
import type { Variant } from "@/lib/tone";
import type { Competition, Remedy } from "@/lib/types";
import { cn } from "@/lib/utils";
import { wire } from "@/lib/wire";

/** What brings a league up to date: read it again, run the sync from Settings, or renew the session. */
export type Remedial = "refresh" | "sync" | "renew" | "settings";

/** The banner's words, its tone, and what it offers. */
export type FreshnessLine = { state: string; detail: string; variant: Variant; action: Remedial | null };

/**
 * How `freshness` reads in the banner: the state in words (the tone only finds
 * it), the age and the stale count, and the action that fixes it.
 */
export function freshnessLine(freshness: Freshness, now: Date = new Date()): FreshnessLine {
  const { session, as_of, synced_at, stale } = freshness;
  const staleness = stale > 0 ? ` · ${stale} stale` : "";
  const tone: Variant = stale > 0 ? "warn" : "ok";

  switch (session) {
    case "live":
      return { state: "Live", detail: staleness.replace(/^ · /, ""), variant: tone, action: null };
    case "ok":
      return {
        state: "Session",
        detail: (as_of ? `read ${ago(as_of, now)}` : "not read yet") + staleness,
        variant: tone,
        action: "refresh",
      };
    case "capture":
      return {
        // Only the person's browser can sync, so a sync come due is asked for in so many words.
        state: freshness.sync_due ? "Sync needed" : "Browser sync",
        detail: (synced_at ? `synced ${ago(synced_at, now)}` : "never synced") + staleness,
        variant: freshness.sync_due ? "warn" : tone,
        action: "sync",
      };
    case "expired":
      return {
        state: "Session expired",
        detail: (synced_at ? `synced ${ago(synced_at, now)}` : "") + staleness,
        variant: "fail",
        action: freshness.renews ? "renew" : "settings",
      };
  }
}

/** The remedy each action that leaves the banner hands to `RemedyAction`. */
function remedyOf(action: "sync" | "renew" | "settings", platform: string): Remedy {
  const label = { sync: "Sync now", renew: "Refresh from Ardia", settings: "Open Settings" }[action];

  return { action: action === "renew" ? "renew" : "settings", label, platform, url: "", command: "" };
}

export const FreshnessBanner = Html.component({
  name: "FreshnessBanner",
  props: Schema.Struct({ competition: wire<Competition>(), league: Schema.String }),
  model: Schema.Null,
  message: Schema.Never,
  queries: {
    freshness: {
      query: GetFreshness,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league }),
    },
  },
}).make({
  init: () => null,
  update: ($) => $.model,
  view: (h) => {
    const { competition, league } = h.props;
    const freshness = Option.getOrUndefined(AsyncResult.value(h.queries.freshness));

    // Nothing until it has answered, and nothing on a failure: the page below says that one in full.
    if (!freshness) return h.div.class("hidden");

    const line = freshnessLine(freshness);
    const expired = line.variant === "fail";
    const due = freshness.sync_due;

    return h.div
      .attrs({
        role: expired ? "alert" : "status",
        "data-freshness": freshness.session,
        class: cn(
          "flex min-h-9 flex-wrap items-center gap-x-3 gap-y-1 border-b px-5 py-1.5 text-[12px]",
          expired ? "border-destructive/30 bg-destructive/8" : due ? "border-warn/30 bg-warn/8" : "border-border bg-card",
        ),
      })
      .children(
        Badge(h, { variant: line.variant, appearance: "status", class: "normal-case tracking-normal" }).children(line.state),
        line.detail && h.span.class("font-mono text-muted-foreground").children(line.detail),
        line.action &&
          h.div
            .class("ml-auto")
            .children(
              line.action === "refresh"
                ? // Where the server can fetch what is stale itself, it does; elsewhere what it keeps is dropped.
                  freshness.syncs
                  ? SyncNow(h, { key: "sync-now", props: { platform: competition.platform, league } })
                  : Refresh(h, { key: "sync", props: { competition: competition.key, league, label: "Sync now" } })
                : RemedyAction(h, { key: "remedy", props: { remedy: remedyOf(line.action, competition.platform) } }),
            ),
      );
  },
});
