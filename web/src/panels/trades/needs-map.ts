/**
 * Every team's needs, on the Trades page, ranked by how well each fits yours:
 * its spares against what you are short of, and its shortfalls against what
 * you can spare. A row opens the shop with that team. Where the league's moves
 * are profiled, how each manager plays and his trades sit beside his fit: a
 * dealer is who to call first.
 */
import type { Html } from "@effect/ui/html";
import { type ManagerProfiles, profileOf } from "@/components/league/managers/profiles";
import { StyleTag } from "@/components/league/managers/style";
import type { TeamNeeds } from "@/components/league/rosters/needs";
import { Meta } from "@/components/ui/label";
import { ListCard } from "@/components/ui/list";
import { Table, Td, Th } from "@/components/ui/table";
import { Clickable } from "@/lib/clickable";
import { cn } from "@/lib/utils";

/** The most a fit counts to: past three matching margins a team is as good a partner as any. */
export const FIT_MOST = 3;

/** How a team fits you: its spares you are short of, its shortfalls you can spare, and how many in all. */
export type Fit = { gives: string[]; takes: string[]; fit: number };

/** How a team fits you: its spares you are short of, and its shortfalls you can spare. */
export function fitOf(theirs: TeamNeeds, mine: TeamNeeds | undefined): Fit {
  const gives = theirs.spare.filter((m) => mine?.weak.includes(m));
  const takes = theirs.weak.filter((m) => mine?.spare.includes(m));

  return { gives, takes, fit: Math.min(FIT_MOST, gives.length + takes.length) };
}

/** Every other team, best fit first; ties keep the server's order. */
export function ranked(needs: readonly TeamNeeds[]): (Fit & { team: TeamNeeds })[] {
  const mine = needs.find((n) => n.is_mine);

  return needs.flatMap((team) => (team.is_mine ? [] : [{ team, ...fitOf(team, mine) }])).sort((a, b) => b.fit - a.fit);
}

export function NeedsMap<M>(
  h: Html.H<M>,
  {
    needs,
    profiles,
    onTeam,
  }: { needs: readonly TeamNeeds[]; profiles?: ManagerProfiles | undefined; onTeam: (teamId: string) => M },
) {
  const mine = needs.find((n) => n.is_mine);
  const rows = ranked(needs);

  if (rows.length === 0) return null;

  return ListCard(h, {
    title: "Needs map",
    count: mine && mine.weak.length > 0 ? `you're short ${mine.weak.join(" ")}` : undefined,
    children: [
      Table(h).children(
        h.thead.children(
          h.tr.children(
            Th(h).children("Team"),
            Th(h).children("Short"),
            Th(h).children("Spare"),
            Th(h, "text-right").children("Fit"),
            profiles && Th(h).children("Style"),
            // The style's hint says the trades too, so a phone keeps the column it needs.
            profiles && Th(h, "hidden text-right sm:table-cell").children("Trades"),
          ),
        ),
        h.tbody.children(
          rows.map(({ team, gives, takes, fit }) => {
            const profile = profileOf(profiles, { id: team.team_id, name: team.team });

            return Clickable(h, "tr", onTeam(team.team_id))
              .key(team.team_id)
              .attrs({ class: "cursor-pointer hover:bg-muted", "aria-label": `Shop with ${team.team}` })
              .children(
                Td(h).children(h.span.class("block max-w-[14rem] truncate").children(team.team)),
                Td(h).children(Margins(h, team.weak, takes)),
                Td(h).children(Margins(h, team.spare, gives)),
                Td(h, "whitespace-nowrap text-right").children(Dots(h, fit)),
                profiles && Td(h).children(profile && StyleTag(h, { profile, profiles })),
                profiles &&
                  Td(h, "hidden text-right font-mono sm:table-cell").children(profile ? String(profile.trades) : "—"),
              );
          }),
        ),
      ),
      Meta(h, { as: "p", class: "px-4 py-2" }).children("Bold: what fits you. A row shops with that team."),
    ],
  });
}

/** A team's margins, the ones that fit you in bold: the weight says it, not only a color. */
function Margins<M>(h: Html.H<M>, margins: readonly string[], fitting: readonly string[]) {
  if (margins.length === 0) return h.span.class("text-muted-foreground").children("—");

  return h.span.class("flex flex-wrap gap-x-1.5").children(
    margins.map((m) =>
      h.span
        .key(m)
        .class(cn(fitting.includes(m) ? "font-semibold text-foreground" : "text-muted-foreground"))
        .children(m),
    ),
  );
}

/** "●●○": the fit as filled dots, said in words to a screen reader. */
function Dots<M>(h: Html.H<M>, fit: number) {
  return h.span
    .attrs({ role: "img", "aria-label": `fit ${fit} of ${FIT_MOST}`, class: "tracking-widest" })
    .children(Array.from({ length: FIT_MOST }, (_, i) => (i < fit ? "●" : "○")).join(""));
}
