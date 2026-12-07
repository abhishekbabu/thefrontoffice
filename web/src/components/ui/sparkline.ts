/**
 * A run of figures as a line too small for an axis: the shape of a trend
 * beside the number that states it. Stroked in the text's color, so a caller
 * tones it as it tones the text; the figures themselves are said elsewhere,
 * and its name says what the line is.
 */
import type { Html } from "@effect/ui/html";
import { cn } from "@/lib/utils";

const WIDTH = 48;
const HEIGHT = 16;

/** Room for the stroke at the top and bottom, so a peak is not clipped. */
const PAD = 1.5;

/**
 * The points of `values` (oldest first) across the box, the lowest at the
 * foot and the highest at the top; a flat run sits in the middle.
 */
export function sparkPoints(values: readonly number[], width = WIDTH, height = HEIGHT): string {
  if (values.length === 0) return "";

  const low = Math.min(...values);
  const span = Math.max(...values) - low;
  const step = values.length > 1 ? width / (values.length - 1) : 0;
  const y = (v: number) => (span === 0 ? height / 2 : PAD + (height - 2 * PAD) * (1 - (v - low) / span));

  return values.map((v, i) => `${round(i * step)},${round(y(v))}`).join(" ");
}

const round = (n: number) => Math.round(n * 10) / 10;

/** `values` as a line, named `label`; nothing where there are fewer than two to draw a line through. */
export function Sparkline<M>(h: Html.H<M>, { values, label, class: extra }: { values: readonly number[]; label: string; class?: string | undefined }) {
  if (values.length < 2) return null;

  return h.svg
    .attrs({
      xmlns: "http://www.w3.org/2000/svg",
      width: String(WIDTH),
      height: String(HEIGHT),
      viewBox: `0 0 ${WIDTH} ${HEIGHT}`,
      fill: "none",
      stroke: "currentColor",
      "stroke-width": "1.5",
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      role: "img",
      "aria-label": label,
    })
    .attr("class", cn("shrink-0 overflow-visible", extra))
    .children(h.polyline.attrs({ points: sparkPoints(values) }));
}
