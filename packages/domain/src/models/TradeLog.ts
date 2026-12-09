import { Schema } from "effect"
import { Instant } from "./Time"
import { OfferCall, TradeMeasure } from "./Season"

export const LogMeasure = Schema.Literals(["points", "value"])

export type LogMeasure = typeof LogMeasure.Type

/** The call on an offer when it was evaluated, kept so the trade it became can be read against it. */
export const KeptVerdict = Schema.Struct({
  team_id: Schema.String,
  giving_ids: Schema.Array(Schema.String),
  receiving_ids: Schema.Array(Schema.String),
  call: OfferCall,
  playoffs_change: Schema.Number.annotate({ description: "What it did to your playoff chance, as priced then." }),
  total: Schema.Number.annotate({ description: "Your expected gain over the rest of the season, as priced then." }),
  measure: TradeMeasure,
  at: Instant.annotate({ description: "When it was evaluated, in UTC." }),
}).annotate({
  identifier: "KeptVerdict",
  description: "The call on an offer when it was evaluated, kept so the trade it became can be read against it.",
})

export type KeptVerdict = typeof KeptVerdict.Type

/** One side of a trade made, and what its players have scored since it went through. */
export const TradedSide = Schema.Struct({
  players: Schema.Array(Schema.String),
  player_ids: Schema.Array(Schema.String),
  scored: Schema.NullOr(Schema.Number).annotate({
    description: "What its players have scored since, in the log's measure; None until one of them has played.",
  }),
  games: Schema.Int.annotate({ description: "The games — or, where a week is one game, the weeks — that counts." }),
}).annotate({
  identifier: "TradedSide",
  description: "One side of a trade made, and what its players have scored since it went through.",
})

export type TradedSide = typeof TradedSide.Type

/** One trade you made: when, with whom, each side since, and the call on it where it was evaluated first. */
export const LoggedTrade = Schema.Struct({
  when: Instant.annotate({ description: "When it went through, in UTC." }),
  team_id: Schema.String,
  team: Schema.String.annotate({ description: "The other side, as the league names it." }),
  gave: TradedSide,
  got: TradedSide,
  verdict: Schema.NullOr(KeptVerdict).annotate({
    description: "The call when it was evaluated as an offer; None where it never was.",
  }),
}).annotate({
  identifier: "LoggedTrade",
  description: "One trade you made: when, with whom, each side since, and the call on it where it was evaluated first.",
})

export type LoggedTrade = typeof LoggedTrade.Type

/** Every trade you made this season, newest first. */
export const TradeLog = Schema.Struct({
  trades: Schema.Array(LoggedTrade),
  measure: LogMeasure,
}).annotate({ identifier: "TradeLog", description: "Every trade you made this season, newest first." })

export type TradeLog = typeof TradeLog.Type
