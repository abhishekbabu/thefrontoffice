/**
 * The verdict a drawer opens on for a player you could bring in: streamer or
 * keeper, why, and who goes for him. No second judgement: it reads the to-do
 * list's move of him (an add, or FPL's transfer) and the wire's own card of him
 * as the Players page's "For your needs" card does, so the drawer and that card
 * never disagree. Where the league's waivers take blind bids, what to bid on
 * him closes it: the suggestion for his position, and what it beats.
 */
import { Html } from "@effect/ui/html";
import { Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { bidNote, bidText, type PositionBids } from "@/components/league/managers/bids";
import { NEEDS } from "@/components/league/players/wire-query";
import { dropOf, helpsOf } from "@/components/league/players/picks";
import { pickupLabel } from "@/components/league/moves/marks";
import { roleText } from "@/components/league/roles/role-chip";
import { Verdict } from "@/components/ui/verdict";
import { GetFreeAgents } from "@/lib/queries/free-agents";
import { GetWeek } from "@/lib/queries/week";
import { wire } from "@/lib/wire";
import type { Variant } from "@/lib/tone";
import type { Action, PlayerCard } from "@/lib/types";

/** The to-do list's move bringing `player` in: an add off the wire, or a transfer; none where it names none. */
export function moveFor(actions: readonly Action[] | null | undefined, player: string): Action | undefined {
  return (actions ?? []).find(
    (a) => (a.kind === "waiver" || a.kind === "transfer") && a.players.some((p) => p.side === "in" && p.player_id === player),
  );
}

/**
 * The verdict on bringing him in, as a label, its tone and a sentence: the
 * to-do list's reason where it names the move, else the wire's read of him —
 * the needs he fills and the role he holds until a teammate is back — then
 * who goes, then what to bid where blind bids decide it (`bid`). Where
 * neither says anything of him, the bid alone; null where there is none.
 */
export function pickupVerdict(
  move: Action | undefined,
  card: PlayerCard | undefined,
  bid: PositionBids | null = null,
): { label: string; variant: Variant; reason: string } | null {
  const pickup = move?.pickup ?? card?.pickup ?? null;

  if (!move && !pickup) return bid ? { label: `Bid ${bidText(bid)}`, variant: "info", reason: `${bidNote(bid)}.` } : null;

  const label = pickup ? pickupLabel(pickup) : move?.kind === "transfer" ? "Transfer in" : "Add";
  const helps = card ? helpsOf({ card, move }) : (move?.swings ?? []);
  const role = card?.dependence?.direction === "boosted" ? `${roleText(card.dependence)}.` : "";
  const why = move?.reason || [helps.length > 0 ? `Helps ${helps.join(", ")}.` : "", role].filter(Boolean).join(" ");
  const drop = dropOf(move);

  return {
    label,
    variant: pickup === "keeper" ? "ok" : "info",
    reason: [
      [why, drop ? `Drop ${drop}.` : ""].filter(Boolean).join(" ") || move?.title || "",
      bid ? `Bid ${bidText(bid)}: ${bidNote(bid).replace(/^Beats/, "beats")}.` : "",
    ]
      .filter(Boolean)
      .join(" "),
  };
}

/**
 * His pickup verdict, read from the to-do list and, where he is on the wire,
 * his card on it ranked by your needs; nothing where neither names him.
 */
export const PickupVerdict = Html.component({
  name: "PickupVerdict",
  props: Schema.Struct({
    competition: Schema.String,
    league: Schema.String,
    player: Schema.String,
    /** Whether nobody holds him, so the wire has a card of him. */
    available: Schema.Boolean,
    /** The league's winning blind bids at his position, where waivers take them. */
    bid: Schema.NullOr(wire<PositionBids>()),
  }),
  model: Schema.Null,
  message: Schema.Never,
  queries: {
    week: { query: GetWeek, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
    wire: {
      query: GetFreeAgents,
      args: ({ props }) =>
        props.available ? { competition: props.competition, league: props.league, ...NEEDS, ids: [props.player] } : undefined,
    },
  },
  restore: false,
}).make({
  init: () => null,
  update: ($) => $.model,
  view: (h) => {
    const week = AsyncResult.isSuccess(h.queries.week) ? h.queries.week.value : undefined;
    const page = AsyncResult.isSuccess(h.queries.wire) ? h.queries.wire.value : undefined;
    const card = page?.players.find((c) => c.player_id === h.props.player);
    const verdict = pickupVerdict(moveFor(week?.actions, h.props.player), card, h.props.bid);

    return verdict === null ? h.span.class("contents") : h.div.class("px-5 pb-2").children(Verdict(h, verdict));
  },
});
