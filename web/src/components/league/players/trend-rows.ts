/**
 * A usage trend as one line reads it: the shares that moved, each as its
 * season figure to its recent one with an arrow that says which way, and the
 * line of its games. The Trends page lists them; Today names the top one.
 */
import type { Html } from "@effect/ui/html";
import { Sparkline } from "@/components/ui/sparkline";
import { ToneMark } from "@/components/ui/tone-mark";
import type { components } from "@/lib/schema";
import { cn } from "@/lib/utils";

type UsageTrend = components["schemas"]["UsageTrend"];

type Opportunity = components["schemas"]["Opportunity"];

/** A figure as a share reads it: a percentage's whole points, a small rate to two places, a count whole. */
export function figure(value: number, percent: boolean): string {
  if (percent) return String(Math.round(value * 100));

  if (Math.abs(value) < 1) return value.toFixed(2).replace(/^(-?)0\./, "$1.");

  return Math.abs(value) < 10 ? value.toFixed(1) : String(Math.round(value));
}

/** "Min 21→31": the season figure, then the recent one. */
export function moveText(m: Opportunity): string {
  return `${m.label} ${figure(m.season, m.percent)}→${figure(m.recent, m.percent)}`;
}

/** The two moves a row shows: those that moved, biggest first against the season, then the steady in his order. */
export function keyMoves(trend: UsageTrend): Opportunity[] {
  const size = (m: Opportunity) => (m.way === "flat" ? -1 : Math.abs(m.recent - m.season) / Math.max(Math.abs(m.season), 1e-9));

  return [...trend.measures].sort((a, b) => size(b) - size(a)).slice(0, 2);
}

const WAYS = { up: "up", down: "down", flat: "steady" } as const;

const TONE = { up: "good", down: "warning", flat: "neutral" } as const;

const ARROWS = { good: "↑", warning: "↓", neutral: "" } as const;

/**
 * A row's key moves in his own order, so every row reads its shares alike, each arrow saying which way so the colour
 * need not; a phone shows only the one that moved most.
 */
export function Moves<M>(h: Html.H<M>, trend: UsageTrend, extra?: string) {
  const kept = keyMoves(trend);
  const most = kept[0];

  return h.span.class(cn("flex min-w-0 items-baseline gap-3 font-mono text-[12px] tabular-nums", extra)).children(
    ...trend.measures.filter((m) => kept.includes(m)).map((m) =>
      h.span
        .key(m.label)
        .class(cn("whitespace-nowrap", m !== most && "max-sm:hidden"))
        .children(
          ToneMark(h, {
            value: moveText(m),
            tone: TONE[m.way],
            marks: ARROWS,
            label: `${m.label} ${WAYS[m.way]}, ${figure(m.season, m.percent)} to ${figure(m.recent, m.percent)}`,
          }),
        ),
    ),
  );
}

/** The line of his lead share's games, toned by which way it moved. */
export function TrendLine<M>(h: Html.H<M>, trend: UsageTrend) {
  const lead = trend.measures[0];

  if (lead === undefined) return null;

  return Sparkline(h, {
    values: lead.run,
    label: `${lead.label} by game`,
    class: lead.way === "up" ? "text-ok" : lead.way === "down" ? "text-warn" : "text-muted-foreground",
  });
}
