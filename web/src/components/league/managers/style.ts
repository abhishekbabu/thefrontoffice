/**
 * How a manager plays as a one-word tag — dealer, streamer, holder — where a
 * row names a team, his figures and the league's rule for the word on hover.
 */
import type { Html } from "@effect/ui/html";
import { type ManagerProfile, type ManagerProfiles, profileSaid } from "@/components/league/managers/profiles";
import { Badge, type BadgeVariants } from "@/components/ui/badge";
import { Hint } from "@/components/ui/overlays/hint";

/** What makes a style here, by the league's own thresholds: "Dealer: 2+ trades, the league's top quarter". */
export function styleRule(style: ManagerProfile["style"], profiles: ManagerProfiles): string {
  const adds = profiles.streamer_adds.toFixed(1);

  if (style === "dealer") return `Dealer: ${profiles.dealer_trades}+ trades, the league's top quarter`;

  if (style === "streamer") return `Streamer: over ${adds} adds/wk, the league's median`;

  return `Holder: ${adds} adds/wk or fewer, the league's median`;
}

/** A dealer is who to call; the rest read plainly. The word carries it, not the colour. */
const VARIANTS: Record<ManagerProfile["style"], BadgeVariants["variant"]> = {
  dealer: "info",
  streamer: "muted",
  holder: "muted",
};

/** The style as a tag, its figures and the league's rule for it on hover. */
export function StyleTag<M>(h: Html.H<M>, { profile, profiles }: { profile: ManagerProfile; profiles: ManagerProfiles }) {
  const note = `${profileSaid(profile)}. ${styleRule(profile.style, profiles)}.`;

  return Hint(h, {
    key: `style-${profile.team}`,
    props: { label: note, name: `${profile.style}. ${note}`, class: "shrink-0" },
    slots: { content: Badge(h, { variant: VARIANTS[profile.style], appearance: "label" }).children(profile.style) },
  });
}
