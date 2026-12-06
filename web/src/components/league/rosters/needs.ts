import type { Html } from "@effect/ui/html";
import { Meta } from "@/components/ui/label";
import { Hint } from "@/components/ui/overlays/hint";
import type { Answer, LeagueApi } from "@/lib/queries/cache";

export type TeamNeeds = Answer<LeagueApi["needs"]>[number];

/**
 * What a team needs, on one quiet line: what it is short of, what it can
 * spare, and who is due back with no spot. Nothing where it needs nothing.
 */
export function NeedsLine<M>(h: Html.H<M>, needs: TeamNeeds | undefined) {
  const said = needs ? needsSaid(needs) : "";

  return said ? Meta(h, { class: "block px-5 pt-3" }).children(said) : null;
}

/** "Short: FT%, AST · Spare: REB · No room: Kawhi Leonard back ~12 Dec"; empty where it needs nothing. */
export function needsSaid(needs: TeamNeeds): string {
  const parts = [
    needs.weak.length > 0 && `Short: ${needs.weak.join(", ")}`,
    needs.spare.length > 0 && `Spare: ${needs.spare.join(", ")}`,
    needs.crunch.length > 0 && `No room: ${needs.crunch.map((p) => `${p.name} ${p.detail}`).join(", ")}`,
  ];

  return parts.filter(Boolean).join(" · ");
}

/** The most margins a table cell names on each side; the rest wait for the hint. */
const IN_CELL = 2;

/** "Short FT%, AST… · Spare REB · 1 no room": a table cell's worth; empty where it needs nothing. */
export function needsBrief(needs: TeamNeeds): string {
  const named = (margins: readonly string[]) =>
    margins.slice(0, IN_CELL).join(", ") + (margins.length > IN_CELL ? "…" : "");

  const parts = [
    needs.weak.length > 0 && `Short ${named(needs.weak)}`,
    needs.spare.length > 0 && `Spare ${named(needs.spare)}`,
    needs.crunch.length > 0 && `${needs.crunch.length} no room`,
  ];

  return parts.filter(Boolean).join(" · ");
}

/** A team's needs in a table cell, in full on hover, focus and tap; nothing where it needs nothing. */
export function NeedsCell<M>(h: Html.H<M>, needs: TeamNeeds | undefined) {
  const said = needs ? needsSaid(needs) : "";

  if (!needs || !said) return null;

  return Hint(h, {
    key: `needs:${needs.team_id}`,
    props: { label: said, name: `${needs.team}: ${said}`, dotted: true, class: "whitespace-nowrap" },
    slots: { content: needsBrief(needs) },
  });
}
