/**
 * Whose absence a player's role hangs on, as one chip: "Boosted: Schröder out,
 * back ~12 Dec", "Behind Fears, Green". The figures behind it — his line
 * without them and beside them, and how many games each rests on — are its
 * hint. Read off `RoleDependence` alone, so a row and a drawer say it alike in
 * every competition that sends one.
 */
import type { Html } from "@effect/ui/html";
import { Badge, type BadgeVariants } from "@/components/ui/badge";
import { Hint } from "@/components/ui/overlays/hint";
import { dayMonth } from "@/lib/days";
import type { PlayerCard } from "@/lib/types";

/** Whose absence his role hangs on, and which way, as the server reads it. */
export type RoleDependence = NonNullable<PlayerCard["dependence"]>;

const SUFFIXES = new Set(["jr", "jr.", "sr", "sr.", "ii", "iii", "iv", "v"]);

/** "Bowers" of "Brock Bowers", and "Harrison" of "Marvin Harrison Jr.". */
export function surname(name: string): string {
  const parts = name.split(/\s+/).filter(Boolean);

  while (parts.length > 1 && SUFFIXES.has(parts[parts.length - 1]!.toLowerCase())) parts.pop();

  return parts[parts.length - 1] ?? name;
}

/** The soonest day any of them is expected back, "2026-12-12"; null where no source dates one. */
export function soonestReturn(role: RoleDependence): string | null {
  const days = role.teammates.flatMap((mate) => (mate.expected_return?.day ? [mate.expected_return.day] : []));

  return days.length ? days.sort()[0]! : null;
}

/** The chip's words: which way, and who. */
export function roleText(role: RoleDependence): string {
  const names = role.teammates.map((mate) => surname(mate.name)).join(", ");

  if (role.direction === "behind") return `Behind ${names}`;

  if (role.direction === "leans") return `Needs ${names}`;

  const back = soonestReturn(role);

  return `Boosted: ${names} out${back ? `, back ~${dayMonth(back)}` : ""}`;
}

/**
 * His role in a status cell's few words: "boost until 21 Dec" while a dated
 * teammate is out, "needs Hart", "behind Fears".
 */
export function roleShort(role: RoleDependence): string {
  const names = role.teammates.map((mate) => surname(mate.name)).join(", ");

  if (role.direction === "behind") return `behind ${names}`;

  if (role.direction === "leans") return `needs ${names}`;

  const back = soonestReturn(role);

  return back ? `boost → ${dayMonth(back)}` : `boost: ${names} out`;
}

/** A role that ends on a return warns; one behind a teammate is plain; one that needs him is information. */
const VARIANTS: Record<RoleDependence["direction"], BadgeVariants["variant"]> = {
  boosted: "warn",
  behind: "muted",
  leans: "info",
};

/** `short`: the status column's few words ("boost until 21 Dec") rather than the whole reading. */
export function RoleChip<M>(h: Html.H<M>, { id, role, short = false }: { id: string; role: RoleDependence; short?: boolean }) {
  const text = short ? roleShort(role) : roleText(role);
  // Short, it truncates to fit a status cell, and its hint says it whole.
  const note = short ? `${roleText(role)}. ${role.label}: ${role.figures}` : `${role.label}: ${role.figures}`;

  const badge = Badge(h, {
    variant: VARIANTS[role.direction],
    appearance: "label",
    // In full, truncating only where its cell runs out of room. Block to truncate, which drops the
    // badge's flex centring: a line as tall as the badge puts the words back in its middle.
    class: short ? "block max-w-full truncate px-1.5 leading-5" : undefined,
  }).children(text);

  return Hint(h, {
    key: `role-${id}`,
    props: { label: note, name: `${text}. ${note}`, class: short ? "min-w-0 max-w-full" : undefined },
    slots: { content: badge },
  });
}
