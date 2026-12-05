/**
 * The day a stored figure was printed, beside a row whose figures are older
 * than they stay fresh: said in words, so the warning tone only finds it.
 */
import type { Html } from "@effect/ui/html";
import { Badge } from "@/components/ui/badge";

/** "22 Nov", in the viewer's own zone. */
export function printedOn(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export function AsOf<M>(h: Html.H<M>, iso: string) {
  return Badge(h, { variant: "warn", appearance: "label", class: "shrink-0 normal-case tracking-normal" }).children(
    `as of ${printedOn(iso)}`,
  );
}
