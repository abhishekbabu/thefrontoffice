import type { Answer, LeagueApi } from "@/lib/queries/cache";

export type TeamNeeds = Answer<LeagueApi["needs"]>[number];

/** "Short: FT%, AST · Spare: REB · No room: Kawhi Leonard back ~12 Dec"; empty where it needs nothing. */
export function needsSaid(needs: TeamNeeds): string {
  const parts = [
    needs.weak.length > 0 && `Short: ${needs.weak.join(", ")}`,
    needs.spare.length > 0 && `Spare: ${needs.spare.join(", ")}`,
    needs.crunch.length > 0 && `No room: ${needs.crunch.map((p) => `${p.name} ${p.detail}`).join(", ")}`,
  ];

  return parts.filter(Boolean).join(" · ");
}
