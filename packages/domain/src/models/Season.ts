import { Schema } from "effect"
import { IsoDate } from "./Time"
import { Acceptance } from "./Acceptance"
import { Standing } from "./Contest"
import { Stat } from "./Values"

export const OfferCall = Schema.Literals(["accept", "close", "decline"])

export type OfferCall = typeof OfferCall.Type

export const TradeClosure = Schema.Literals(["deadline_passed", "season_over", "no_season"])

export type TradeClosure = typeof TradeClosure.Type

export const TradeMeasure = Schema.Literals(["points", "categories"])

export type TradeMeasure = typeof TradeMeasure.Type

export const TradeRank = Schema.Literals(["playoffs_change", "total"])

export type TradeRank = typeof TradeRank.Type

/** What a trade does to one margin a categories week is won on, over the regular season left: how often you take it now, where that leaves it (`Contest`'s standings), and how far the trade moves it. */
export const CategoryFit = Schema.Struct({
  name: Schema.String.annotate({ description: "As the league abbreviates it: 'PTS', 'FG%'." }),
  before: Schema.Number.annotate({
    description: "Your chance of taking it in a regular-season week left, without the trade.",
  }),
  standing: Standing.annotate({ description: "Where `before` leaves it: yours, either way, or theirs." }),
  change: Schema.Number.annotate({ description: "That chance with the trade, less without it." }),
}).annotate({
  identifier: "CategoryFit",
  description:
    "What a trade does to one margin a categories week is won on, over the regular season left: how often you\ntake it now, where that leaves it (`Contest`'s standings), and how far the trade moves it.",
})

export type CategoryFit = typeof CategoryFit.Type

/** A trade worth offering, priced in what it does to the playoff race and to the playoffs themselves. */
export const TradeIdea = Schema.Struct({
  team_id: Schema.String,
  team: Schema.String.annotate({ description: "The manager to offer it to." }),
  giving: Schema.Array(Schema.String),
  receiving: Schema.Array(Schema.String),
  giving_ids: Schema.Array(Schema.String).annotate({
    description: "Who you give, by player id, in the order of `giving`: to open them.",
  }),
  receiving_ids: Schema.Array(Schema.String).annotate({
    description: "Who you get, by player id, in the order of `receiving`.",
  }),
  playoffs: Schema.Number.annotate({ description: "Your chance of a playoff place with the trade made." }),
  playoffs_change: Schema.Number.annotate({ description: "That chance less your chance without it." }),
  their_playoffs_change: Schema.Number.annotate({
    description: "The same for the other side: what you would hand a rival.",
  }),
  points: Schema.Number.annotate({
    description:
      "Your starters' projected points a week over the regular season left, with the trade less without it — or, where `Trades.measure` is categories, the categories you expect to win a week.",
  }),
  their_points: Schema.Number.annotate({
    description: "The same for theirs over every week left, which is the case for them saying yes.",
  }),
  playoff_points: Schema.NullOr(Schema.Number).annotate({
    description: "Your starters' projected points a playoff week, with the trade less without it.",
  }),
  total: Schema.Number.annotate({
    description:
      "Your starters' expected points over the rest of the season, with the trade less without it: every regular-season week left, and each playoff week weighed by your chance of being in it.",
  }),
  their_playoffs: Schema.Number.annotate({
    description: "Their chance of a playoff place before the trade: out of it, they have only worth to weigh.",
  }),
  pickup: Schema.String.annotate({
    description: "The free agent added to the roster spot a two-for-one frees, where not the list's shared one.",
  }),
  form: Schema.Array(Stat).annotate({
    description:
      "The players in it whose own games move their price off their projection, and why, each said on the first trade he is in.",
  }),
  acceptance: Schema.NullOr(Acceptance).annotate({
    description: "Whether the other side would take it: on the names each side gives, and on their weeks.",
  }),
}).annotate({
  identifier: "TradeIdea",
  description: "A trade worth offering, priced in what it does to the playoff race and to the playoffs themselves.",
})

export type TradeIdea = typeof TradeIdea.Type

/** A counter to an offer received: the trade priced, and why the other side might take it. */
export const Counter = Schema.Struct({
  idea: TradeIdea,
  pitch: Schema.Array(Schema.String).annotate({
    description: "What it does for the other side, from its needs: the weak margins it lifts, the spot it frees.",
  }),
}).annotate({
  identifier: "Counter",
  description: "A counter to an offer received: the trade priced, and why the other side might take it.",
})

export type Counter = typeof Counter.Type

/** The counters worth sending back, best first, priced as the trades worth offering are. */
export const Counters = Schema.Struct({
  counters: Schema.Array(Counter),
  measure: TradeMeasure,
  ranked_by: TradeRank,
  punted: Schema.Array(Schema.String).annotate({
    description: "The categories the league's build punts, which your side was measured without; none for no build.",
  }),
}).annotate({
  identifier: "Counters",
  description: "The counters worth sending back, best first, priced as the trades worth offering are.",
})

export type Counters = typeof Counters.Type

/** One match a club plays in a week to come, as a fixture grid cell reads it. */
export const Opposition = Schema.Struct({
  opponent: Schema.String.annotate({ description: "The club faced, as a table spells it: 'ARS'." }),
  home: Schema.Boolean,
  difficulty: Schema.Int.annotate({
    description: "The league's own 1-5 rating of the match for the club facing it; 5 hardest.",
  }),
}).annotate({
  identifier: "Opposition",
  description: "One match a club plays in a week to come, as a fixture grid cell reads it.",
})

export type Opposition = typeof Opposition.Type

/** One week of a player's run: no match is a blank, two a double. */
export const FixtureWeek = Schema.Struct({
  week: Schema.Int,
  games: Schema.Array(Opposition),
}).annotate({
  identifier: "FixtureWeek",
  description: "One week of a player's run: no match is a blank, two a double.",
})

export type FixtureWeek = typeof FixtureWeek.Type

/** One player's matches over the weeks ahead, with why the row is worth a look. */
export const FixtureRun = Schema.Struct({
  player_id: Schema.String,
  player: Schema.String,
  detail: Schema.String.annotate({ description: "Position and club: 'MID · LIV'." }),
  weeks: Schema.Array(FixtureWeek).annotate({
    description: "One per week the grid covers, in order, a blank included.",
  }),
  flags: Schema.Array(Schema.String).annotate({
    description: "What earns the row its place, in words: 'blank GW14', 'double GW15', '3 hard', 'injured'.",
  }),
}).annotate({
  identifier: "FixtureRun",
  description: "One player's matches over the weeks ahead, with why the row is worth a look.",
})

export type FixtureRun = typeof FixtureRun.Type

/** A trade somebody offered you, by player id: who you would give, who you would get, and from whom. */
export const Offer = Schema.Struct({
  team_id: Schema.String.annotate({ description: "The team offering it." }),
  giving_ids: Schema.Array(Schema.String).annotate({ description: "Your players it asks for." }),
  receiving_ids: Schema.Array(Schema.String).annotate({ description: "Their players it gives you." }),
}).annotate({
  identifier: "Offer",
  description: "A trade somebody offered you, by player id: who you would give, who you would get, and from whom.",
})

export type Offer = typeof Offer.Type

/** An offer priced as a trade worth offering is: what it does to your playoff race and your weeks, and the call. */
export const OfferVerdict = Schema.Struct({
  call: OfferCall,
  idea: TradeIdea.annotate({ description: "The offer priced: its figures for you and for them." }),
  measure: TradeMeasure,
  decided_by: TradeRank.annotate({
    description:
      "The figure the call reads: your playoff chance, or once that is safe, your expected points over the rest of the season.",
  }),
  fit: Schema.Array(CategoryFit).annotate({
    description:
      "Each category a week is won on, weakest first, as the offer moves your chance of taking it; empty in a points league.",
  }),
  untouchable: Schema.Array(Schema.String).annotate({
    description: "Players it asks for whom you marked untouchable, by name.",
  }),
  punted: Schema.Array(Schema.String).annotate({
    description: "The categories the league's build punts, which your side was measured without; none for no build.",
  }),
}).annotate({
  identifier: "OfferVerdict",
  description:
    "An offer priced as a trade worth offering is: what it does to your playoff race and your weeks, and the call.",
})

export type OfferVerdict = typeof OfferVerdict.Type

/** One coming week for your roster: what its best lineup projects, and what to do if that is short. */
export const WeekAhead = Schema.Struct({
  week: Schema.Int,
  points: Schema.Number.annotate({ description: "Your best legal lineup's projection that week." }),
  missing: Schema.Array(Schema.String).annotate({
    description: "Regular starters who will not play that week, and why: 'Josh Allen (bye)'.",
  }),
  short_by: Schema.Number.annotate({
    description: "How far the week falls below the usual one; negative where it is above.",
  }),
  short: Schema.Boolean.annotate({ description: "Whether the week falls far enough below the usual to act on." }),
  light: Schema.Array(Schema.String).annotate({
    description: "Regulars with few games that week, where a week counts games: 'Jalen Brunson (2 games)'.",
  }),
  heavy: Schema.Boolean.annotate({
    description: "Whether most clubs play four or more games that week: a stream brings more of them.",
  }),
  provisional: Schema.Boolean.annotate({
    description: "Whether the league has days of that week still to schedule, so its games are a floor.",
  }),
  fix: Schema.String.annotate({ description: "The pickup that closes most of the gap, and who to drop for him." }),
  gain: Schema.Number.annotate({ description: "What that pickup adds to the week, in its competition's measure." }),
}).annotate({
  identifier: "WeekAhead",
  description:
    "One coming week for your roster: what its best lineup projects, and what to do if that is short.\n\nByes and injuries are known weeks out, and a week where several land at\nonce is a loss that can be seen coming: this is where it is seen, while\nthere is a waiver run or two to fix it.",
})

export type WeekAhead = typeof WeekAhead.Type

/** The next few weeks for your roster, soonest first, each measured against the same usual week. */
export const Outlook = Schema.Struct({
  usual: Schema.NullOr(Schema.Number).annotate({
    description: "What your best lineup projects in a typical one of these weeks. None once none are left.",
  }),
  measure: Schema.Literals(["proj", "games"]).annotate({
    description:
      "What a week's `points` count: projected points, or the games the daily lineups can start where a week is won on how many games are played.",
  }),
  weeks: Schema.Array(WeekAhead),
  run_weeks: Schema.Array(Schema.Int).annotate({
    description:
      "The weeks a fixture grid covers, soonest first — where the competition projects its weeks ahead as fixtures rather than as lineups. Empty otherwise.",
  }),
  runs: Schema.Array(FixtureRun).annotate({
    description: "The players whose run has something to act on — a blank, a double, a hard stretch, a doubt.",
  }),
  clear: Schema.Int.annotate({ description: "Players on the roster whose run has nothing to flag, left off `runs`." }),
  warnings: Schema.Array(Stat).annotate({
    description: "Each week a blank or a double lands on the roster, naming who: 'GW14' — '3 blank: Saka, Rice, Raya'.",
  }),
}).annotate({
  identifier: "Outlook",
  description: "The next few weeks for your roster, soonest first, each measured against the same usual week.",
})

export type Outlook = typeof Outlook.Type

/** One of the league's playoff periods still to play, for one player: his club's games in it and how soft. */
export const PlayoffPeriod = Schema.Struct({
  label: Schema.String.annotate({ description: "The period as the league names it: 'W15'." }),
  games: Schema.Int.annotate({ description: "His club's games in it; nought is a bye." }),
  detail: Schema.String.annotate({ description: "Whom they are against and how soft: '@ KC, 3rd-toughest'." }),
}).annotate({
  identifier: "PlayoffPeriod",
  description:
    "One of the league's playoff periods still to play, for one player: his club's games in it and how soft.",
})

export type PlayoffPeriod = typeof PlayoffPeriod.Type

/** One player's schedule over the league's playoff periods still to play: what a stash or a trade is for. */
export const PlayoffRun = Schema.Struct({
  periods: Schema.Array(PlayoffPeriod).annotate({ description: "Each playoff period left, soonest first." }),
  games: Schema.Int.annotate({ description: "His club's games over them." }),
  strength: Schema.Number.annotate({
    description:
      "Those games against the usual run, each weighed by its opponent's softness at his position: 1 is a typical club's run, 1.1 a tenth more — more games, softer ones, or both.",
  }),
  summary: Schema.String.annotate({
    description: "The run in a cell: '11 games · 9th-easiest', '9th-easiest · W15 bye'.",
  }),
}).annotate({
  identifier: "PlayoffRun",
  description: "One player's schedule over the league's playoff periods still to play: what a stash or a trade is for.",
})

export type PlayoffRun = typeof PlayoffRun.Type

/** One trade giving the player shopped: who you would get, from whom, and the call on it as an offer. */
export const ShopTarget = Schema.Struct({
  call: OfferCall.annotate({
    description: "The call this trade would get as an offer received: accept, close, decline.",
  }),
  idea: TradeIdea,
  fit: Schema.Array(CategoryFit).annotate({
    description:
      "Each category a week is won on, weakest first, as the trade moves your chance of taking it; empty in a points league.",
  }),
  pitch: Schema.Array(Schema.String).annotate({
    description: "What it does for the other side, from its needs: the weak margins it lifts, the spot it frees.",
  }),
}).annotate({
  identifier: "ShopTarget",
  description: "One trade giving the player shopped: who you would get, from whom, and the call on it as an offer.",
})

export type ShopTarget = typeof ShopTarget.Type

/** Where one of your players could go: the trades giving him, accepts first, each priced as an offer is. */
export const Shopping = Schema.Struct({
  player_id: Schema.String,
  player: Schema.String.annotate({ description: "His name, as the trades list him; empty where none was found." }),
  targets: Schema.Array(ShopTarget),
  measure: TradeMeasure,
  ranked_by: TradeRank,
  untouchable: Schema.Boolean.annotate({ description: "Whether you marked him untouchable: never shopped." }),
  punted: Schema.Array(Schema.String).annotate({
    description: "The categories the league's build punts, which your side was measured without; none for no build.",
  }),
}).annotate({
  identifier: "Shopping",
  description: "Where one of your players could go: the trades giving him, accepts first, each priced as an offer is.",
})

export type Shopping = typeof Shopping.Type

/** Whether a league takes trades now, why not where it does not, and its deadline where the league names one. */
export const TradeWindow = Schema.Struct({
  open: Schema.Boolean,
  closed_because: Schema.NullOr(TradeClosure).annotate({ description: "Why it is closed; null while it is open." }),
  deadline: Schema.NullOr(IsoDate).annotate({
    description: "The last day the league takes a trade, where its settings name one and it is known.",
  }),
}).annotate({
  identifier: "TradeWindow",
  description:
    "Whether a league takes trades now, why not where it does not, and its deadline where the league names one.",
})

export type TradeWindow = typeof TradeWindow.Type

/** The trades worth offering, best first, with what most of them share said once rather than on each. */
export const Trades = Schema.Struct({
  ideas: Schema.Array(TradeIdea),
  measure: TradeMeasure.annotate({
    description: "What each idea's figures for a lineup count: fantasy points, or expected categories won.",
  }),
  window: TradeWindow.annotate({
    description: "Whether the league takes trades now, and its deadline: none are listed while it is closed.",
  }),
  ranked_by: TradeRank.annotate({
    description:
      "The figure on each idea the list is ordered by: your playoff chance, or once that is safe, your starters' expected points over the rest of the season.",
  }),
  pickup: Schema.String.annotate({
    description:
      "The free agent most of the two-for-ones would add to the spot they free; an idea names its own pickup only where it is someone else.",
  }),
  punted: Schema.Array(Schema.String).annotate({
    description: "The categories the league's build punts, which your side was measured without; none for no build.",
  }),
}).annotate({
  identifier: "Trades",
  description: "The trades worth offering, best first, with what most of them share said once rather than on each.",
})

export type Trades = typeof Trades.Type
