import { Schema } from "effect"

export const MarketCall = Schema.Literals(["sell_high", "hold", "buy_low"])

export type MarketCall = typeof MarketCall.Type

export const Trend = Schema.Literals(["up", "down", "flat"])

export type Trend = typeof Trend.Type

/** The call on a player's price, with the figures it rests on, a game in his league's scoring. */
export const MarketRead = Schema.Struct({
  call: MarketCall,
  recent: Schema.Number.annotate({ description: "What he gave a game over his last few games." }),
  season: Schema.Number.annotate({ description: "What he gave a game this season." }),
  prior: Schema.NullOr(Schema.Number).annotate({ description: "What he gave a game last season; null where unread." }),
  inflated: Schema.Boolean.annotate({
    description: "Whether his role is one he has only while a teammate is out, with a return dated.",
  }),
  measure: Schema.String.annotate({ description: "What the figures count, a game: 'pts', 'value'." }),
  trend: Trend.annotate({
    description: "Which way his last few games run against his season, by the call's own margin.",
  }),
  strong: Schema.Boolean.annotate({
    description:
      "Whether the call is one to act on rather than a lean: a run twice the margin a call needs, or a dated role and a hot run agreeing. A roster flags only these.",
  }),
  trading: Schema.Boolean.annotate({
    description: "Whether the league takes trades now; while it does not, the call is said as form (`FORM_WORDS`).",
  }),
  label: Schema.String.annotate({
    description: "The call in words: 'Sell high', or while trades are closed his form: 'Peaking'.",
  }),
  reasons: Schema.String.annotate({
    description:
      "The figures behind the call: '24.1 pts lately · 18.0 season · 17.2 last season · role ends when a\nteammate returns'.",
  }),
}).annotate({
  identifier: "MarketRead",
  description:
    "The call on a player's price, with the figures it rests on, a game in his league's scoring.\n\nNever projections alone: his recent games against his season and the\nseason before, and whether his role is one a teammate's return ends.",
})

export type MarketRead = typeof MarketRead.Type
