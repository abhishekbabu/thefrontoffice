/**
 * Whether the other side would take a trade, in a word on a pill — likely,
 * maybe, long shot — with why on hover: "they give a top-10 name for a
 * top-60". Shown wherever a trade is: the list found, a shop's targets, an
 * offer weighed, its counters.
 */
import type { Html } from "@effect/ui/html";
import { Badge } from "@/components/ui/badge";
import { Hint } from "@/components/ui/overlays/hint";
import type { Variant } from "@/lib/tone";
import type { TradeIdea } from "@/lib/types";

type Judged = NonNullable<TradeIdea["acceptance"]>;

/** How a judged trade reads on its pill. */
export interface Accepting {
  label: string;
  variant: Variant;
  why: string;
}

const WORDS: Record<Judged["likelihood"], { label: string; variant: Variant }> = {
  likely: { label: "Likely", variant: "ok" },
  maybe: { label: "Maybe", variant: "muted" },
  long_shot: { label: "Long shot", variant: "warn" },
};

/** The pill's word, its tone, and the reasons it carries on hover. */
export function accepting(acceptance: Judged): Accepting {
  return { ...WORDS[acceptance.likelihood], why: acceptance.reasons.join(" · ") };
}

/** The pill, its reasons in a tooltip; nothing for a trade never judged. */
export function Acceptance<M>(h: Html.H<M>, { key, idea }: { key: string; idea: TradeIdea }) {
  if (!idea.acceptance) return null;

  const { label, variant, why } = accepting(idea.acceptance);
  const pill = Badge(h, { variant, appearance: "status" }).children(label);

  return why
    ? Hint(h, { key: `accept-${key}`, props: { label: why, name: `${label}: ${why}` }, slots: { content: pill } })
    : pill;
}
