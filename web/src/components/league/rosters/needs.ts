import type { Html } from "@effect/ui/html";
import { Meta } from "@/components/ui/label";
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
