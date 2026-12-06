/**
 * The trades you made, on the Trades page: one a row, what each side has
 * scored since, and the call the app gave on it as an offer, where it was asked.
 */
import { Html } from "@effect/ui/html";
import { Cause, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Badge } from "@/components/ui/badge";
import { Meta } from "@/components/ui/label";
import { ListCard } from "@/components/ui/list";
import { CardNote } from "@/components/ui/state";
import { Table, Td, Th } from "@/components/ui/table";
import { percentPoints, signed } from "@/lib/format";
import type { Answer, LeagueApi } from "@/lib/queries/cache";
import { GetTradeLog } from "@/lib/queries/trades";
import type { Variant } from "@/lib/tone";
import type { Competition, League } from "@/lib/types";
import { wire } from "@/lib/wire";

type TradeLog = Answer<LeagueApi["tradeLog"]>;

type LoggedTrade = TradeLog["trades"][number];

type Side = LoggedTrade["gave"];

const CALLED: Record<NonNullable<LoggedTrade["verdict"]>["call"], { label: string; variant: Variant }> = {
  accept: { label: "Accept", variant: "ok" },
  close: { label: "Close", variant: "muted" },
  decline: { label: "Decline", variant: "warn" },
};

export const TradeLogCard = Html.component({
  name: "TradeLogCard",
  props: Schema.Struct({ competition: wire<Competition>(), league: wire<League>() }),
  model: Schema.Null,
  message: Schema.Never,
  queries: {
    log: {
      query: GetTradeLog,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id }),
    },
  },
  restore: false,
}).make({
  init: () => null,
  update: {},
  view: (h) => {
    const result = h.queries.log;
    const log = AsyncResult.isSuccess(result) ? result.value : null;
    const unit = log?.measure === "value" ? "value" : "pts";

    return ListCard(h, {
      title: "Trades made",
      count: log ? `${log.trades.length}` : undefined,
      loading: AsyncResult.isInitial(result),
      error: AsyncResult.isFailure(result) ? Cause.squash(result.cause) : null,
      children: [
        log?.trades.length === 0 && CardNote(h).children("No trades made."),
        log !== null &&
          log.trades.length > 0 &&
          Table(h).children(
            h.thead.children(
              h.tr.children(
                Th(h).children("Date"),
                Th(h).children("Gave"),
                Th(h).children("Got"),
                Th(h).children("With"),
                Th(h, "text-right").children(`Since, ${unit}`),
                Th(h).children("Call then"),
              ),
            ),
            h.tbody.children(
              log.trades.map((trade) =>
                h.tr.key(`${trade.when}-${trade.team_id}-${trade.gave.player_ids.join()}`).children(
                  Td(h, "whitespace-nowrap").children(day(trade.when)),
                  Td(h).children(Players(h, trade.gave)),
                  Td(h).children(Players(h, trade.got)),
                  Td(h, "whitespace-nowrap").children(trade.team),
                  Td(h, "whitespace-nowrap text-right tabular-nums").children(Since(h, trade)),
                  Td(h).children(Called(h, trade)),
                ),
              ),
            ),
          ),
      ],
    });
  },
});

/** "20 Nov": the day it went through, in the viewer's own zone. */
function day(iso: string): string {
  return new Date(iso).toLocaleDateString([], { day: "numeric", month: "short" });
}

const NO_GAMES = "no games yet";

/** One side's players, a line each, with what they have scored since and over how many games. */
function Players<M>(h: Html.H<M>, side: Side) {
  return [
    ...side.players.map((name) => h.span.key(name).class("block whitespace-nowrap").children(name)),
    Meta(h, { class: "block whitespace-nowrap tabular-nums" }).children(
      side.scored === null ? NO_GAMES : `${side.scored.toFixed(1)} in ${side.games} g`,
    ),
  ];
}

/**
 * What you got less what you gave since, signed so it reads without the tint; null until either side has played.
 * A side that has not played yet has given you nothing, so once the other has it counts as none.
 */
export function net(trade: LoggedTrade): number | null {
  if (trade.got.scored === null && trade.gave.scored === null) return null;

  return (trade.got.scored ?? 0) - (trade.gave.scored ?? 0);
}

function Since<M>(h: Html.H<M>, trade: LoggedTrade) {
  const gained = net(trade);

  if (gained === null) return h.span.class("text-muted-foreground").children(NO_GAMES);

  return h.span.class(gained > 0 ? "text-ok" : gained < 0 ? "text-warn" : "").children(signed(gained));
}

/** The call on it as an offer, with the playoff odds it was priced at; a dash where it was never asked. */
function Called<M>(h: Html.H<M>, trade: LoggedTrade) {
  const verdict = trade.verdict;

  if (!verdict) return h.span.class("text-muted-foreground").children("—");

  const { label, variant } = CALLED[verdict.call];

  return h.span
    .class("flex items-center gap-1.5 whitespace-nowrap")
    .children(
      Badge(h, { variant, appearance: "status" }).children(label),
      Meta(h).children(`odds ${percentPoints(verdict.playoffs_change)}`),
    );
}
