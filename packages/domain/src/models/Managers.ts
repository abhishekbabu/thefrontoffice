import { Schema } from "effect"

export const ManagerStyle = Schema.Literals(["dealer", "streamer", "holder"])

export type ManagerStyle = typeof ManagerStyle.Type

/** A team a manager has traded with, and how often. */
export const TradePartner = Schema.Struct({
  team: Schema.String,
  trades: Schema.Int,
}).annotate({ identifier: "TradePartner", description: "A team a manager has traded with, and how often." })

export type TradePartner = typeof TradePartner.Type

/** One manager's season of moves, and the style it reads as. */
export const ManagerProfile = Schema.Struct({
  team: Schema.String,
  team_id: Schema.String.annotate({
    description: "The team by the platform's identifier, which a table row or a drawer's owner joins on.",
  }),
  is_mine: Schema.Boolean,
  trades: Schema.Int.annotate({ description: "Trades completed this season." }),
  adds: Schema.Int.annotate({
    description: "Players added off the wire — free-agent adds, waiver claims, transfers in.",
  }),
  adds_per_week: Schema.Number,
  days_between_adds: Schema.NullOr(Schema.Number).annotate({
    description: "The mean days between one add and his next; null with fewer than two dated adds.",
  }),
  style: ManagerStyle,
  partners: Schema.Array(TradePartner).annotate({ description: "Whom he has traded with, most trades first." }),
}).annotate({ identifier: "ManagerProfile", description: "One manager's season of moves, and the style it reads as." })

export type ManagerProfile = typeof ManagerProfile.Type

/** The winning blind bids on players of one position, and the bid that beats most of them. */
export const PositionBids = Schema.Struct({
  position: Schema.String,
  bids: Schema.Int.annotate({ description: "Winning bids on record at this position." }),
  median: Schema.Number,
  top: Schema.Int,
  suggested: Schema.Int.annotate({
    description:
      "The least whole bid above the league's `ManagerProfiles.beat_share` of past winning bids at this position, or across every position where it has too few of its own (`pooled`).",
  }),
  beats: Schema.Number.annotate({ description: "The share of past winning bids the suggestion is above, 0 to 1." }),
  pooled: Schema.Boolean.annotate({
    description: "Whether the suggestion is read from every position's bids, this one having too few.",
  }),
}).annotate({
  identifier: "PositionBids",
  description: "The winning blind bids on players of one position, and the bid that beats most of them.",
})

export type PositionBids = typeof PositionBids.Type

/** Every manager's profile, and the league's own thresholds that sort them into a style. */
export const ManagerProfiles = Schema.Struct({
  profiles: Schema.Array(ManagerProfile).annotate({ description: "Every team, most trades first." }),
  weeks: Schema.Int.annotate({ description: "The weeks the profiles are counted over." }),
  dealer_trades: Schema.Int.annotate({
    description: "The fewest trades that read as a dealer here: the league's top quarter by trades, and never one.",
  }),
  streamer_adds: Schema.Number.annotate({
    description: "Adds a week a streamer is above: the league's median manager's. At or under it, a holder.",
  }),
  beat_share: Schema.Number.annotate({ description: "The share of past winning bids a suggested bid is set to beat." }),
  bids: Schema.Array(PositionBids).annotate({
    description: "By position, most bids first, where the league's waivers go to blind bids; empty where none do.",
  }),
}).annotate({
  identifier: "ManagerProfiles",
  description: "Every manager's profile, and the league's own thresholds that sort them into a style.",
})

export type ManagerProfiles = typeof ManagerProfiles.Type
