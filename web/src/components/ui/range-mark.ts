/**
 * A player's week as a range, on one line: "6 ─■── 19", his floor and ceiling
 * either side of a short track with his median marked on it. The marker's
 * place is the shape the numbers make, so it reads without colour; the full
 * figures are its tooltip and its accessible name.
 */
import type { Html } from "@effect/ui/html";
import { Hint } from "@/components/ui/overlays/hint";
import type { Action } from "@/lib/types";
import { cn } from "@/lib/utils";

/** A start/sit's two ranges, and whether the odds turned it. */
type RangeCall = NonNullable<Action["ranges"]>;

/** One player's simulated week: floor, median and ceiling. */
type ScoreRange = RangeCall["start"];

/** "6", "10.9", "−1.5": a figure of the range, to a decimal place under ten and none from it. */
export function figure(value: number): string {
  const text = Math.abs(value) >= 10 ? value.toFixed(0) : value.toFixed(1).replace(/\.0$/, "");

  return text.replace("-", "−");
}

/** "Floor 6 · median 10.9 · ceiling 19": the range in full, as its tooltip says it. */
export function said(range: ScoreRange): string {
  return `Floor ${figure(range.floor)} · median ${figure(range.median)} · ceiling ${figure(range.ceiling)}`;
}

/**
 * What the range is counted in and over, where that is not one game in the league's points: "value, 3 games",
 * "3PTM". A week's total never reads as a game's figure, nor a category's as the league's value.
 */
export function measured(range: ScoreRange): string {
  return [range.unit, range.games > 1 ? `${range.games} games` : ""].filter(Boolean).join(", ");
}

/** The tag beside the mark: "3g" for a range summing several games, so it never reads beside a game's figure. */
function tagged(range: ScoreRange): string {
  return range.games > 1 ? `${range.games}g` : "";
}

/** Where the median sits along the track, as a share of it: the middle where the range has no width. */
export function placed(range: ScoreRange): number {
  const width = range.ceiling - range.floor;

  return width > 0 ? Math.min(1, Math.max(0, (range.median - range.floor) / width)) : 0.5;
}

/** One range, opening its figures in full on hover and focus. `key` is unique on the page. */
export function RangeMark<M>(
  h: Html.H<M>,
  { key, range, class: extra }: { key: string; range: ScoreRange; class?: string | undefined },
) {
  const over = measured(range);
  const full = `${said(range)}${over ? ` (${over})` : ""}, the 10th to 90th percentile of his simulated weeks`;
  const tag = tagged(range);

  return Hint(h, {
    key,
    props: { label: full, name: `Range ${full}`, class: cn("shrink-0", extra) },
    slots: {
      content: h.span
        .attr("class", "inline-flex items-center gap-1 font-mono text-[11px] tabular-nums text-muted-foreground")
        .children(
          figure(range.floor),
          h.span.attrs({ "aria-hidden": "true", class: "relative h-px w-8 bg-border" }).children(
            h.span
              .attrs({
                "data-median": "",
                class: "absolute top-1/2 size-1.5 -translate-x-1/2 -translate-y-1/2 rounded-[1px] bg-foreground",
              })
              .style({ left: `${placed(range) * 100}%` }),
          ),
          figure(range.ceiling),
          tag && h.span.attrs({ "aria-hidden": "true", class: "text-[10px] text-muted-foreground/70" }).children(tag),
        ),
    },
  });
}

/** A start/sit's two ranges, the start's first: "6 ─■── 19 vs 7 ─■─ 13". */
export function RangePair<M>(h: Html.H<M>, { key, ranges }: { key: string; ranges: RangeCall }) {
  return h.span
    .class("inline-flex flex-wrap items-center gap-1.5")
    .children(
      RangeMark(h, { key: `${key}-start`, range: ranges.start }),
      h.span.class("text-[11px] text-muted-foreground").children("vs"),
      RangeMark(h, { key: `${key}-sit`, range: ranges.sit }),
    );
}
