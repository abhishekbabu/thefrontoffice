/** Trades: the ones worth offering, an offer received priced as one, and the ones you made. */
import { Query } from "@effect/ui";
import { Schema } from "effect";
import { ApiError, api } from "@/lib/api";
import { wire } from "@/lib/wire";
import { tags, fields, FRESH, fetching, type Answer, type LeagueApi } from "@/lib/queries/cache";

export class GetTrades extends Query.Service<GetTrades>()("api/Trades", {
  args: fields.league,
  success: wire<Answer<LeagueApi["trades"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) =>
    fetching(() => api.league(competition, id).trades()),
  );
}

/** Whether the league takes trades now, and why not: read without pricing anything, so it gates what prices. */
export class GetTradeWindow extends Query.Service<GetTradeWindow>()("api/TradeWindow", {
  args: fields.league,
  success: wire<Answer<LeagueApi["tradeWindow"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) =>
    fetching(() => api.league(competition, id).tradeWindow()),
  );
}

/** The trades you made, each beside its call as an offer, with both sides' scoring since. */
export class GetTradeLog extends Query.Service<GetTradeLog>()("api/TradeLog", {
  args: fields.league,
  success: wire<Answer<LeagueApi["tradeLog"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id }) =>
    fetching(() => api.league(competition, id).tradeLog()),
  );
}

/** An offer received, priced as a trade, with the call on it. */
export class EvaluateOffer extends Query.Service<EvaluateOffer>()("api/Offer", {
  args: {
    ...fields.league,
    team_id: Schema.String,
    giving_ids: Schema.Array(Schema.String),
    receiving_ids: Schema.Array(Schema.String),
  },
  success: wire<Answer<LeagueApi["offer"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id, ...offer }) =>
    fetching(() => api.league(competition, id).offer(offer)),
  );
}

/** One of your players shopped: the trades giving him, accepts first, with every team or one. */
export class GetShop extends Query.Service<GetShop>()("api/Shop", {
  args: { ...fields.league, player_id: Schema.String, team_id: Schema.NullOr(Schema.String) },
  success: wire<Answer<LeagueApi["shop"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id, ...asked }) =>
    fetching(() => api.league(competition, id).shop(asked)),
  );
}

/** The counters to an offer received worth sending back, best first. */
export class GetCounters extends Query.Service<GetCounters>()("api/Counters", {
  args: {
    ...fields.league,
    team_id: Schema.String,
    giving_ids: Schema.Array(Schema.String),
    receiving_ids: Schema.Array(Schema.String),
  },
  success: wire<Answer<LeagueApi["counters"]>>(),
  error: ApiError,
  staleTime: FRESH,
  tags: [tags.api, tags.league],
}) {
  static readonly layer = this.toLayer(({ competition, league: id, ...offer }) =>
    fetching(() => api.league(competition, id).counters(offer)),
  );
}
