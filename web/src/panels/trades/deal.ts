/**
 * Everyone in an offer, on both rosters, as the evaluation should be read
 * beside: when each hurt one is due back, whose absence each role hangs on,
 * what his price and trade talk say, and what each team is short of and
 * has coming back with no room. Read off fields the rosters and the verdict
 * already carry, so it shows less wherever a competition sends less.
 */
import type { Html } from "@effect/ui/html";
import { RoleChip } from "@/components/league/roles/role-chip";
import { needsSaid, type TeamNeeds } from "@/components/league/rosters/needs";
import { Meta } from "@/components/ui/label";
import { dayMonth } from "@/lib/days";
import type { Answer, LeagueApi } from "@/lib/queries/cache";
import type { PlayerCard } from "@/lib/types";

type OfferVerdict = Answer<LeagueApi["offer"]>;

/** The name a roster row goes by: the column the server marks as the player's. */
export function named(card: PlayerCard): string {
  const column = Object.entries(card.roles).find(([, role]) => role === "player")?.[0];

  return (column && card.columns[column]) || card.player_id;
}

/** "back ~12 Dec", "back ~12 Dec, unsure", "out, no date"; empty for a player not hurt. */
export function returnSaid(card: PlayerCard): string {
  const back = card.expected_return;

  if (!back) return "";

  if (!back.day) return `${back.status || "out"}, no date`;

  return `back ~${dayMonth(back.day)}${back.firm ? "" : ", unsure"}`;
}

/** His pricing and trade-talk lines on the verdict, by the name the trade lists him under ("Name (POS)"). */
function priced(verdict: OfferVerdict, name: string): string {
  return verdict.idea.form
    .filter((line) => line.label === name || name.startsWith(`${line.label} (`) || line.label.startsWith(name))
    .map((line) => line.value)
    .join(" · ");
}

export function Deal<M>(
  h: Html.H<M>,
  {
    verdict,
    players,
    needs,
  }: { verdict: OfferVerdict; players: readonly PlayerCard[]; needs: readonly TeamNeeds[] },
) {
  const mine = needs.find((n) => n.is_mine);
  const theirs = needs.find((n) => n.team_id === verdict.idea.team_id);

  return h.div.class("flex flex-col gap-1 text-[12.5px]").children(
    players.map((card) => {
      const name = named(card);
      const back = returnSaid(card);
      const said = priced(verdict, name);

      return h.div
        .key(card.player_id)
        .class("flex flex-wrap items-center gap-x-2 gap-y-0.5")
        .children(
          h.span.class("font-medium").children(name),
          back && Meta(h).children(back),
          card.dependence && RoleChip(h, { id: card.player_id, role: card.dependence }),
          said && Meta(h).children(said),
        );
    }),
    theirs && needsSaid(theirs) && Meta(h).children(`${theirs.team}: ${needsSaid(theirs)}`),
    mine && needsSaid(mine) && Meta(h).children(`You: ${needsSaid(mine)}`),
  );
}
