/**
 * How current the league is, on a phone: a dot beside its name that opens the
 * banner, rather than the banner's own row above every page.
 *
 * The state shows as shape as well as hue — a dot while the figures are
 * current, a warning sign once something needs doing — and in words on the
 * control's name and in the banner it opens.
 */
import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Popover } from "@effect/ui-kit";
import { Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { FreshnessBanner, freshnessLine } from "@/components/league/freshness/banner";
import { Icon } from "@/components/ui/icon";
import { GetFreshness } from "@/lib/queries/freshness";
import type { Competition } from "@/lib/types";
import { cn } from "@/lib/utils";
import { wire } from "@/lib/wire";

const DotMessage = UiSchema.TaggedEnum({ RequestedOpen: {}, RequestedClose: {} });

const TONE = { ok: "bg-ok", info: "bg-accent-foreground", warn: "bg-warn", fail: "bg-destructive", muted: "bg-muted-foreground" } as const;

export const FreshnessDot = Html.component({
  name: "FreshnessDot",
  props: Schema.Struct({ competition: wire<Competition>(), league: Schema.String }),
  model: Schema.Struct({ open: Schema.Boolean }),
  message: DotMessage,
  queries: {
    freshness: {
      query: GetFreshness,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league }),
    },
  },
}).make({
  init: () => ({ open: false }),
  update: {
    RequestedOpen: ($) => $.evolve({ open: true }),
    RequestedClose: ($) => $.evolve({ open: false }),
  },
  view: (h, model) => {
    const freshness = Option.getOrUndefined(AsyncResult.value(h.queries.freshness));

    // Nothing until it has answered, the page below saying a failure in full, but in the dot's box: the dot is
    // taller than a phone's name line, so arriving into nothing pushed everything under the header down.
    if (!freshness) return h.span.attrs({ "aria-hidden": "true", class: "size-6 shrink-0" });

    const line = freshnessLine(freshness);
    const alarm = line.variant === "fail" || line.variant === "warn";

    return Popover(h, {
      key: "freshness",
      props: { open: model.open, side: "bottom", align: "start", sideOffset: 6, collisionPadding: 8 },
      onEmit: {
        RequestedOpen: () => DotMessage.RequestedOpen(),
        RequestedClose: () => DotMessage.RequestedClose(),
        Settled: () => undefined,
      },
      view: (popover) =>
        h.span.class("contents").children(
          popover
            .trigger({
              element: h.button.attrs({
                "aria-label": line.detail ? `${line.state}: ${line.detail}` : line.state,
                "data-freshness": freshness.session,
                class: "relative flex size-6 shrink-0 items-center justify-center after:absolute after:-inset-2.5",
              }),
            })
            .children(
              alarm
                ? Icon(h, "triangle-alert", { class: cn("size-4", line.variant === "fail" ? "text-destructive" : "text-warn") })
                : h.span.attrs({ "aria-hidden": "true", class: cn("size-2 rounded-full", TONE[line.variant]) }),
            ),
          popover.portal(h.div)?.children(
            popover.positioner(h.div.class("z-50")).children(
              popover
                .popup(h.div.class("w-[min(24rem,calc(100vw-1rem))] overflow-hidden rounded-lg border border-border bg-card shadow-lg"))
                .children(
                  popover.title(h.h2.class("sr-only")).children("How current this is"),
                  FreshnessBanner(h, { key: "banner", props: { competition: h.props.competition, league: h.props.league } }),
                ),
            ),
          ),
        ),
    });
  },
});
