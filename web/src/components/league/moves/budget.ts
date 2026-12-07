import type { Html } from "@effect/ui/html";
import { Meta } from "@/components/ui/label";
import { toneText } from "@/lib/tone";
import type { Summary } from "@/lib/types";
import { cn } from "@/lib/utils";

/** One thing a league rations moves by: the week's and the wire's alike. */
export type MoveBudget = Summary["budget"][number];

/**
 * What the league rations moves by, as it stands: "2 of 3 adds left",
 * "$37 FAAB", "Waiver #4", "1 FT, next −4". Nothing where it rations none.
 * A spent one is colored too, but its words already say it is spent.
 */
export function Budget<M>(h: Html.H<M>, { budget, class: extra }: { budget: readonly MoveBudget[]; class?: string }) {
  return (
    budget.length > 0 &&
    Meta(h, { class: cn("flex flex-wrap gap-x-2", extra) }).children(
      // Set apart as every other run of facts is, "1 of 3 adds left · Waiver #10", not run together.
      budget.flatMap((b, i) => [
        i > 0 && h.span.key(`${b.kind}-dot`).attr("aria-hidden", "true").children("·"),
        h.span.key(b.kind).attr("class", cn("whitespace-nowrap", toneText(b.tone))).children(b.label),
      ]),
    )
  );
}
