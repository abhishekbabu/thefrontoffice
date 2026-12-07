/**
 * What a player's drawer opens on: the call on him and why, in a sentence,
 * then the newest word about him and how old it is. Advice never rests on the
 * figures alone, so the news sits right under the call rather than a tab away.
 */
import type { Html } from "@effect/ui/html";
import { soonestReturn, surname } from "@/components/league/roles/role-chip";
import { Label } from "@/components/ui/label";
import { Verdict } from "@/components/ui/verdict";
import { dayMonth } from "@/lib/days";
import { ago } from "@/lib/times";
import type { Variant } from "@/lib/tone";
import type { PlayerDetail } from "@/lib/types";

type Market = NonNullable<PlayerDetail["market"]>;

export type Headline = NonNullable<PlayerDetail["latest"]>;

/** Selling high is a move to make, buying low one to look at, holding nothing to do. */
const VARIANTS: Record<Market["call"], Variant> = { sell_high: "warn", buy_low: "ok", hold: "muted" };

/** A figure a game as every table prints one. */
const figure = (value: number) => value.toFixed(1);

/**
 * Why the call is what it is, as a sentence: the role a return ends, where his
 * figures rest on one, then his season against his last few games, and the
 * season before where it was read. "Boosted while Boozer is out (back ~21
 * Dec). 13.2 value a game this season → 9.3 lately."
 */
export function verdictReason(detail: Pick<PlayerDetail, "market" | "dependences">): string {
  const market = detail.market;

  if (!market) return "";

  const run = `${figure(market.season)} ${market.measure} a game this season → ${figure(market.recent)} lately`;
  const prior = market.prior === null || market.prior === undefined ? "" : `, ${figure(market.prior)} last season`;

  return [market.inflated ? borrowedRole(detail.dependences) : "", `${run}${prior}.`].filter(Boolean).join(" ");
}

/**
 * The roles his header chips, less the one the verdict's sentence already names ("Boosted while Knueppel is out"):
 * said once, in the sentence that rests on it.
 */
export function unsaid(detail: Pick<PlayerDetail, "market" | "dependences">): PlayerDetail["dependences"] {
  if (!detail.market?.inflated) return detail.dependences;

  const said = detail.dependences.find((role) => role.direction === "boosted");

  return detail.dependences.filter((role) => role !== said);
}

/** Whose absence his role is borrowed from, and when they are due back: the sentence a sell-high rests on. */
function borrowedRole(dependences: PlayerDetail["dependences"]): string {
  const boost = dependences.find((role) => role.direction === "boosted");

  if (!boost) return "His role ends when a teammate returns.";

  const back = soonestReturn(boost);
  const names = boost.teammates.map((mate) => surname(mate.name)).join(", ");

  return `Boosted while ${names} ${boost.teammates.length > 1 ? "are" : "is"} out${back ? ` (back ~${dayMonth(back)})` : ""}.`;
}

/** The call on his price and why, in a sentence; nothing where no call is made on him. */
export function PlayerVerdict<M>(h: Html.H<M>, detail: PlayerDetail) {
  const market = detail.market;

  return (
    market &&
    h.div
      .class("px-5 pb-2")
      .children(Verdict(h, { label: market.label, variant: VARIANTS[market.call], reason: verdictReason(detail) }))
  );
}

/** The newest headline about him, how long ago it ran, linked to the story. `now` is for a test's clock. */
export function LatestHeadline<M>(h: Html.H<M>, headline: Headline, now: Date = new Date()) {
  const text = headline.url
    ? h.a
        .attrs({ href: headline.url, target: "_blank", rel: "noreferrer", class: "underline-offset-2 hover:underline" })
        .children(headline.text)
    : h.span(headline.text);

  return h.p
    .class("flex items-baseline gap-2 px-5 pb-2 text-[13px] leading-snug")
    .children(
      Label(h, { class: "shrink-0" }).children(`Latest · ${ago(headline.published, now)}`),
      h.span.class("min-w-0 text-foreground").children(text),
    );
}
