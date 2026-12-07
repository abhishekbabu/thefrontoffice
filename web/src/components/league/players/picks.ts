/**
 * "For your needs": the few free agents worth an add for what your team is short of.
 *
 * The page ranked by your needs leads with the to-do list's adds, so the
 * first of these is the add the week's page names — the two never disagree
 * on who is best. Each says what the add is for, what he helps with, his
 * games left and value where the competition reads them, and who goes.
 */
import type { Html } from "@effect/ui/html";
import { pickupLabel } from "@/components/league/moves/marks";
import { cellOf } from "@/components/league/players/wire-rows";
import { playerName } from "@/components/league/rosters/roster-table";
import { Badge } from "@/components/ui/badge";
import { Meta } from "@/components/ui/label";
import { ListCard, ListRow } from "@/components/ui/list";
import { RangeMark } from "@/components/ui/range-mark";
import { toneText } from "@/lib/tone";
import type { Action, PlayerCard, Stat } from "@/lib/types";

/** One of the picks: the player, and the to-do list's add of him where it names one. */
export type Pick = { card: PlayerCard; move: Action | undefined };

/** The fewest picks shown, and the most: the to-do list's adds, topped up from the ranking. */
const PICKS = { least: 3, most: 5 } as const;

/**
 * The picks a page ranked by your needs leads with: every add the to-do list
 * names (they lead the page), topped up to three from the ranking after
 * them, and never more than five.
 */
export function picksOf(page: { players: readonly PlayerCard[]; picks: readonly Action[] }): Pick[] {
  const moves = new Map(page.picks.map((move) => [move.player_id, move]));
  const count = Math.min(PICKS.most, Math.max(PICKS.least, moves.size));

  return page.players.slice(0, count).map((card) => ({ card, move: moves.get(card.player_id) }));
}

/** Who the to-do list drops for this add, by name; none where it fills an open spot. */
export function dropOf(move: Action | undefined): string | undefined {
  return move?.players.find((p) => p.side === "out")?.name;
}

/** What a pick helps with: the categories the to-do list says the add swings, else the needs he gives most of. */
export function helpsOf({ card, move }: Pick): readonly string[] {
  return move && move.swings.length > 0 ? move.swings : card.helps;
}

/**
 * His week as a pick reads it: the competition's own read where it sends one
 * ('vs BUF · 12.4 proj', 'Double · 9.2 xP', toned), else his games left and
 * value from the columns that hold them ('3 g', 'val 10.9'). Empty where neither.
 */
export function weekOf(card: PlayerCard): { text: string; tone: Stat["tone"] }[] {
  if (card.this_week) return [{ text: `${card.this_week.label} · ${card.this_week.value}`, tone: card.this_week.tone }];

  const games = cellOf(card, "games");
  const value = cellOf(card, "value");

  return [
    ...(games ? [{ text: `${games} g`, tone: "neutral" as const }] : []),
    ...(value ? [{ text: `val ${value}`, tone: "neutral" as const }] : []),
  ];
}

/** The picks, each opening his drawer; nothing where there are none. */
export function NeedsPicks<M>(
  h: Html.H<M>,
  { picks, short, onOpen }: { picks: readonly Pick[]; short: readonly string[]; onOpen: (id: string) => M },
) {
  if (picks.length === 0) return null;

  return ListCard(h, {
    title: "For your needs",
    count: short.length > 0 ? `short ${short.join(" ")}` : undefined,
    children: picks.map((pick) => PickRow(h, pick, onOpen)),
  });
}

function PickRow<M>(h: Html.H<M>, pick: Pick, onOpen: (id: string) => M) {
  const { card, move } = pick;
  const pickup = move?.pickup ?? card.pickup;
  const helps = helpsOf(pick);
  const drop = dropOf(move);

  return ListRow(h, { onClick: onOpen(card.player_id), class: "flex-wrap items-center" })
    .key(card.player_id)
    .children(
      Badge(h, { variant: pickup === "keeper" ? "ok" : pickup === "streamer" ? "info" : "muted", class: "w-[4.5rem] justify-center" }).children(
        pickup ? pickupLabel(pickup) : "Add",
      ),
      h.span.class("font-medium").children(playerName(card)),
      helps.length > 0 && Meta(h).children(helps.join(" · ")),
      h.span.class("ml-auto flex items-center gap-3 font-mono text-[12px] tabular-nums").children(
        ...weekOf(card).map(({ text, tone }) => h.span.key(text).class(toneText(tone)).children(text)),
        card.range && RangeMark(h, { key: `range-${card.player_id}`, range: card.range }),
        move?.chance && h.span.children(move.chance.value),
        drop && Meta(h).children(`drop ${drop}`),
      ),
    );
}
