import { Component } from "@effect/ui";

/** How current the league is, above its page: loaded beside the page, so the first paint carries none of it. */
export const Freshness = Component.lazy("FreshnessBanner", () =>
  import("@/components/league/freshness/banner").then((m) => m.FreshnessBanner),
);
