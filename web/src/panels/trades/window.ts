/**
 * The league's trade window, said once: while it is closed the Trades page
 * opens on one line saying so, and nothing that prices a trade is offered.
 */
import type { Html } from "@effect/ui/html";
import { Cause } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Meta } from "@/components/ui/label";
import { ApiError } from "@/lib/api";
import { dayMonth } from "@/lib/days";
import type { Answer, LeagueApi } from "@/lib/queries/cache";

export type TradeWindow = Answer<LeagueApi["tradeWindow"]>;

/** A window as a stale page meets it: the server refusing a trade asked of a league that takes none. */
export const CLOSED: TradeWindow = { open: false, closed_because: null, deadline: null };

/** Whether a request failed on the server refusing a trade because the league takes none now. */
export function closedIn(result: AsyncResult.AsyncResult<unknown, ApiError>): boolean {
  if (!AsyncResult.isFailure(result)) return false;

  const error = Cause.squash(result.cause);

  return error instanceof ApiError && error.code === "trading_closed";
}

/** "Trades closed · deadline passed 22 Nov", "Trades closed · regular season over"; empty while it is open. */
export function closedSaid(window: TradeWindow): string {
  if (window.open) return "";

  const why =
    window.closed_because === "deadline_passed"
      ? `deadline passed${window.deadline ? ` ${dayMonth(window.deadline)}` : ""}`
      : window.closed_because === "season_over"
        ? "regular season over"
        : window.closed_because === "no_season"
          ? "no season under way"
          : "";

  return why ? `Trades closed · ${why}` : "Trades closed";
}

/** The one line a closed window gets, in place of everything that would price a trade. */
export function TradesClosed<M>(h: Html.H<M>, window: TradeWindow) {
  return Meta(h, { as: "p", class: "px-1 text-[13px]" }).children(closedSaid(window));
}
