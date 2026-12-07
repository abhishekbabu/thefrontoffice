/**
 * Whether every account the app reads is healthy, one line each, with the
 * control that fixes one that is not: what Settings opens on, since it is the
 * question you came with. The keys behind each line sit under Advanced.
 *
 * Every word about a platform is the server's — its group's title, its sync's
 * status and the label of the control that renews it — so a new platform
 * needs nothing here.
 */
import { Html } from "@effect/ui/html";
import { Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/controls/button";
import { Card } from "@/components/ui/card";
import { RemedyAction } from "@/components/ui/error-note";
import type { ApiError } from "@/lib/api";
import { ListLeagues } from "@/lib/queries/app";
import type { Variant } from "@/lib/tone";
import type { CaptureStatus, Competition, SettingsGroup } from "@/lib/types";
import { syncState } from "@/panels/settings-sync";

/** One connection's line: what it is and how it is going, in words, and the tone that finds it. */
export interface Connection {
  readonly key: string;
  readonly text: string;
  readonly status: string;
  readonly variant: Variant;
  /** The label of the control renewing its session from the browser, where one can. */
  readonly renew: string;
  readonly platform: string;
  /** Whether it needs a key set before it reads anything. */
  readonly unset: boolean;
  /** The competitions whose leagues it counts, by key: a platform read through its API, once it has credentials. */
  readonly counted: readonly string[];
}

/**
 * Each platform's line, then the models' — "Yahoo · session · 5 leagues ·
 * last fetched 11:22", "AI · Gemini, then Groq". A platform syncing from the
 * browser says how that is going; any other is connected once a competition
 * it carries has its credentials.
 */
export function connections(
  groups: readonly SettingsGroup[],
  capture: CaptureStatus | null,
  competitions: readonly Competition[],
): Connection[] {
  const platforms = groups.flatMap((group): Connection[] =>
    group.section === "platforms" ? [platformLine(group, capture, competitions)] : [],
  );

  const keys = groups.filter((group) => group.section === "ai").flatMap((group) => group.settings);
  const models = keys.flatMap((setting) => (setting.unlocks && setting.present ? [setting.unlocks] : []));

  return [
    ...platforms,
    {
      key: "ai",
      text: models.length ? `AI · ${models.join(", then ")}` : "AI · no key set",
      status: models.length ? "OK" : "Off",
      variant: models.length ? "ok" : "muted",
      renew: "",
      platform: "",
      unset: models.length === 0,
      counted: [],
    },
  ];
}

/** One platform's line: a browser sync's status where it syncs, else whether its competitions have credentials. */
function platformLine(group: SettingsGroup, capture: CaptureStatus | null, competitions: readonly Competition[]): Connection {
  if (group.syncs && capture !== null) {
    const { text, variant } = syncState(capture);
    const method = capture.methods.find((m) => m.mode === capture.mode);

    return {
      key: group.title,
      text: [group.title, capture.mode, text].filter(Boolean).join(" · "),
      status: variant === "ok" ? "OK" : variant === "warn" ? "Fix" : "Off",
      variant,
      renew: method?.renew ?? "",
      platform: group.platform,
      unset: false,
      // Its sync already says how many leagues it read.
      counted: [],
    };
  }

  const carried = competitions.filter((c) => c.platform === group.platform && c.configured);
  const set = carried.length > 0;

  return {
    key: group.title,
    text: `${group.title} · ${set ? "connected" : "not set"}`,
    status: set ? "OK" : "Off",
    variant: set ? "ok" : "muted",
    renew: "",
    platform: group.platform,
    unset: !set,
    counted: carried.map((c) => c.key),
  };
}

/** The status line of each connection, its fix beside it: a session renewed, or the keys to set it up. */
export function Connections<M>(
  h: Html.H<M>,
  {
    groups,
    capture,
    competitions,
    onSetUp,
  }: {
    groups: readonly SettingsGroup[];
    capture: AsyncResult.AsyncResult<CaptureStatus, ApiError>;
    competitions: AsyncResult.AsyncResult<readonly Competition[], ApiError>;
    onSetUp: M;
  },
) {
  const lines = connections(
    groups,
    AsyncResult.isSuccess(capture) ? capture.value : null,
    AsyncResult.isSuccess(competitions) ? competitions.value : [],
  );

  return Card(h).children(
    lines.map((line) =>
      h.div
        .key(line.key)
        .class("flex min-h-11 flex-wrap items-center gap-x-3 gap-y-1.5 border-b border-border/45 px-4 py-2 last:border-b-0")
        .children(
          // The word carries the state; the tone only finds it.
          Badge(h, { variant: line.variant, appearance: "status", class: "w-11 justify-center" }).children(line.status),
          h.span
            // Grows from a floor, so on a phone a remedy button wraps under it rather than squeezing it to a column.
            .class("min-w-0 flex-[1_1_14rem] text-[13px]")
            .children(line.text, ...line.counted.map((competition) => LeagueCount(h, { key: `leagues-${competition}`, props: { competition } }))),
          line.renew &&
            RemedyAction(h, {
              key: `renew-${line.key}`,
              props: { remedy: { action: "renew", label: line.renew, platform: line.platform, url: "", command: "" } },
            }),
          line.unset && Button(h, { variant: "outline", size: "sm" }).on("click", onSetUp).children("Set up"),
        ),
    ),
  );
}

/** "N leagues", as many as a phrase says it. */
export function leagues(count: number): string {
  return `${count} league${count === 1 ? "" : "s"}`;
}

/**
 * How many leagues one competition holds, after its line: " · 1 league". Read
 * from the list the league switcher loads, so it costs no read of its own;
 * nothing until it has answered, or where it cannot.
 */
const LeagueCount = Html.component({
  name: "LeagueCount",
  props: Schema.Struct({ competition: Schema.String }),
  model: Schema.Null,
  message: Schema.Never,
  queries: { leagues: { query: ListLeagues, args: ({ props }) => ({ competition: props.competition }) } },
  restore: false,
}).make({
  init: () => null,
  update: ($) => $.model,
  view: (h) =>
    AsyncResult.isSuccess(h.queries.leagues) ? h.span(` · ${leagues(h.queries.leagues.value.length)}`) : h.span.class("contents"),
});
