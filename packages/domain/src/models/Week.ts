import { Schema } from "effect"
import { Instant, IsoDate } from "./Time"
import { ClaimWindow } from "./Claims"
import { Contest } from "./Contest"
import { Outcome } from "./League"
import { MoveBudget } from "./Moves"
import { Pickup, StatGroup } from "./Players"
import { RangeCall, ScoreRange } from "./Ranges"
import { Stat, Tone } from "./Values"

export const ActionKind = Schema.Literals(["lineup", "waiver", "trade", "transfer", "chip"])

export type ActionKind = typeof ActionKind.Type

export const BracketStanding = Schema.Literals(["playing", "awaiting", "pending", "bye", "out"])

export type BracketStanding = typeof BracketStanding.Type

export const Decision = Schema.Literals(["AGREE", "OVERRULE", "WAIT"])

export type Decision = typeof Decision.Type

export const Held = Schema.Literals(["starter", "bench", "reserve", "free agent", "waivers", "market"])

export type Held = typeof Held.Type

export const MoveAction = Schema.Literals(["ADD", "DROP", "START", "BENCH", "TRANSFER", "CAPTAIN", "MONITOR"])

export type MoveAction = typeof MoveAction.Type

export const MoveSide = Schema.Literals(["in", "out"])

export type MoveSide = typeof MoveSide.Type

export const RosterMove = Schema.Literals(["waiver", "transfer"])

export type RosterMove = typeof RosterMove.Type

export const SpotScoring = Schema.Literals(["projected", "live", "final"])

export type SpotScoring = typeof SpotScoring.Type

export const Urgency = Schema.Literals(["now", "soon", "later"])

export type Urgency = typeof Urgency.Type

/** When a to-do item stops being possible, and what locks then. */
export const Deadline = Schema.Struct({
  at: Instant.annotate({ description: "When it locks, aware UTC; a page shows it in the viewer's own zone." }),
  locks: Schema.String.annotate({
    description: "What locks then, as the league words it: 'kickoff', 'tip-off', 'GW14 deadline'.",
  }),
}).annotate({
  identifier: "Deadline",
  description:
    "When a to-do item stops being possible, and what locks then.\n\nAn instant rather than a label (`Action.when`), so items from different\nleagues can be put in one order and a page can count down to it. Set only\nwhere the platform publishes the moment: a guessed lock is worse than none.",
})

export type Deadline = typeof Deadline.Type

/** What a move adds, as a figure rather than a sentence: what a to-do row shows beside it, and what a points week's list sums. */
export const Gain = Schema.Struct({
  value: Schema.Number.annotate({ description: "What the move adds, net of anything it costs, counted in `unit`." }),
  unit: Schema.String.annotate({
    description: "What it is counted in, as the league says it: 'pts', 'fpts', 'value'.",
  }),
  over: Schema.String.annotate({
    description:
      "What it is counted over, where that is not the week being played: 'GW15-18', 'a game'. Empty for the week.",
  }),
}).annotate({
  identifier: "Gain",
  description:
    "What a move adds, as a figure rather than a sentence: what a to-do row shows beside it, and what a points\nweek's list sums.",
})

export type Gain = typeof Gain.Type

/** What the manager's decisions make of one to-do item as it reads now. */
export const ItemMark = Schema.Struct({
  hidden: Schema.NullOr(Schema.Literals(["dismissed", "snoozed"])).annotate({
    description: "Hidden by the manager's own decision: dismissed, or snoozed for now.",
  }),
  snoozed_until: Schema.NullOr(Instant).annotate({ description: "When a snooze runs out." }),
  resurfaced: Schema.Boolean.annotate({ description: "Whether a dismissed item has changed since, and so is back." }),
}).annotate({
  identifier: "ItemMark",
  description: "What the manager's decisions make of one to-do item as it reads now.",
})

export type ItemMark = typeof ItemMark.Type

/** One player a to-do item moves, with the figures it is weighed on. */
export const MovePlayer = Schema.Struct({
  side: MoveSide.annotate({ description: "Whether the move brings him in or takes him out." }),
  player_id: Schema.String,
  name: Schema.String,
  position: Schema.String,
  team: Schema.String.annotate({ description: "His real-world club." }),
  held: Held,
  figures: Schema.Array(Stat).annotate({
    description: "The rows he is compared on, labelled alike for every player on the item; '—' where he has none.",
  }),
  as_of: Schema.NullOr(Instant).annotate({
    description:
      "When the platform printed what `figures` read, aware UTC, where a stored copy older than it stays fresh is all there is: the page dates them. Null where every one was read fresh.",
  }),
}).annotate({
  identifier: "MovePlayer",
  description:
    "One player a to-do item moves, with the figures it is weighed on.\n\nEvery player on an item carries the same rows in the same order, so the\nplayer coming in and the one going out read side by side as data — never\nparsed out of a sentence.",
})

export type MovePlayer = typeof MovePlayer.Type

/** The model's judgement on one computed to-do item. */
export const TaskVerdict = Schema.Struct({
  task: Schema.String,
  decision: Decision,
  reason: Schema.String,
}).annotate({ identifier: "TaskVerdict", description: "The model's judgement on one computed to-do item." })

export type TaskVerdict = typeof TaskVerdict.Type

/** One decision the week asks of the manager, and why it is one. */
export const Action = Schema.Struct({
  kind: ActionKind,
  urgency: Urgency,
  key: Schema.String.annotate({
    description:
      "Which decision this is — the hole it fills or the swap it makes — stable while the decision stays the same one, so a verdict finds its row again.",
  }),
  title: Schema.String.annotate({ description: "The move, as an instruction: 'Start Jordyn Tyson over Chris Olave'." }),
  reason: Schema.String.annotate({
    description: "Why, in the league's own facts: 'Olave is ruled out. +11.2 proj pts'.",
  }),
  when: Schema.String.annotate({
    description:
      "The deadline, as a label: 'before kickoff, Thu 22 Oct', 'week 8'. Empty when the platform publishes none — a guessed deadline is worse than no deadline.",
  }),
  deadline: Schema.NullOr(Deadline).annotate({
    description:
      "When the move locks, where the platform says to the minute: the earlier kickoff of the players it moves, a gameweek's deadline. None where it does not, and for a week still to come.",
  }),
  player_id: Schema.String.annotate({ description: "The player the move turns on, to open their detail." }),
  replaces: Schema.String.annotate({
    description:
      "The player the move takes out of the lineup, by id — empty where it fills an empty slot or moves nobody. With `player_id`, what the move does to a lineup.",
  }),
  drop: Schema.String.annotate({
    description:
      "For a pickup, who to release to make room, by id — empty where the roster has a spot open, or the move adds nobody.",
  }),
  pickup: Schema.NullOr(Pickup).annotate({
    description:
      "For an add, what he is added for: 'streamer' (this week's games) or 'keeper' (the rest of the season). None for anything else, and where the league does not say.",
  }),
  claim: Schema.NullOr(ClaimWindow).annotate({
    description: "For an add of a player on waivers, when the claim clears and the games of his it misses.",
  }),
  win_change: Schema.NullOr(Schema.Number).annotate({
    description:
      "How much the move changes the chance of winning this week, from simulating the matchup — 0.028 for +2.8 points of probability.",
  }),
  swings: Schema.Array(Schema.String).annotate({
    description:
      "The categories this week's contest is won on that the move pushes your way, by the league's name for each: 'BLK', 'FT%'. Empty in a points week, and for a move made for the season.",
  }),
  costs: Schema.Array(Schema.String).annotate({
    description:
      "The categories this week's contest is won on that the move pushes the other way, as `swings` names them: what it gives up for them. Empty in a points week, and where it was not priced.",
  }),
  day: Schema.NullOr(IsoDate).annotate({
    description:
      "The day the move is made for, where a lineup is set day by day: a start's, an add's. None for one that holds whatever the day, and where lineups are set by the week.",
  }),
  evidence: Schema.Array(Stat).annotate({
    description:
      "What the move rests on beyond the projection, one line per player it involves — the matchup and the role behind the number. Empty where nothing has been played yet.",
  }),
  players: Schema.Array(MovePlayer).annotate({
    description:
      "Who the move brings in and takes out, figure by figure, for a side-by-side reading. Empty where it moves one player or none: `evidence` says what it rests on then.",
  }),
  verdict: Schema.NullOr(TaskVerdict).annotate({
    description: "The model's judgement, once a report has been run. None before, and for an item it skipped.",
  }),
  stale: Schema.Boolean.annotate({
    description: "Whether the item has changed since `verdict` was given: a verdict on last night's news.",
  }),
  mark: ItemMark.annotate({ description: "What the manager's own decisions make of the item." }),
  gain: Schema.NullOr(Gain).annotate({
    description: "What the move adds, in the league's own measure, where it is counted. None where it is not.",
  }),
  ranges: Schema.NullOr(RangeCall).annotate({
    description:
      "For a start/sit, both players' weeks as the simulation played them, and whether the week's odds turned the start (`RangeCall.stance`). None where either is unranged, and for any other move.",
  }),
  chance: Schema.NullOr(Stat).annotate({
    description:
      "`win_change` as it reads — '+2.8% to win', toned by its sign. Written where the week is presented, so a page and a terminal say it alike; None where unpriced.",
  }),
  fingerprint: Schema.String.annotate({
    description:
      "What this item currently says, so a verdict on an older version of it reads as stale.\n\nEverything a judgement rested on and nothing it produced: the move,\nthe reason, the deadline, the evidence and the figures compared — not the verdict itself.",
  }),
}).annotate({
  identifier: "Action",
  description:
    "One decision the week asks of the manager, and why it is one.\n\nComputed from league state, never by a model: a starter ruled out or a slot\nleft empty is a fact, and the list has to be right before anything is\nasked to judge it.",
})

export type Action = typeof Action.Type

/** Where you stand in the league's playoff bracket in a week: the round, and what it holds in place of a settled opponent where it has none. */
export const BracketSpot = Schema.Struct({
  round: Schema.String.annotate({
    description: "The round, as the league names it: 'Quarterfinals', 'Final, week 1 of 2'.",
  }),
  standing: BracketStanding.annotate({
    description:
      "playing a settled opponent; awaiting one another match still decides; pending while a match of your own decides where you play; bye, through without a match this round; out, in no match at all.",
  }),
  consolation: Schema.Boolean.annotate({ description: "Whether the match is the consolation bracket's." }),
  note: Schema.String.annotate({
    description: "What stands in for, or beside, the opponent: 'Bye', 'Winner of A vs B', '5th-place game'.",
  }),
}).annotate({
  identifier: "BracketSpot",
  description:
    "Where you stand in the league's playoff bracket in a week: the round, and what it holds in place of a\nsettled opponent where it has none.",
})

export type BracketSpot = typeof BracketSpot.Type

/** One scoring category of a category league's week: each side's figure, and who leads it. */
export const CategoryLine = Schema.Struct({
  name: Schema.String.annotate({ description: "The category as the league abbreviates it: 'PTS', 'FG%'." }),
  mine: Schema.String.annotate({
    description: "Your side's figure, as the league prints it; empty before any is recorded.",
  }),
  theirs: Schema.String.annotate({ description: "The other side's figure, the same way." }),
  lead: Schema.NullOr(Schema.Literals(["mine", "theirs", "even"])).annotate({
    description:
      "Who is ahead in it, with the category's own direction read in (fewer turnovers wins). None where there is nothing yet to compare.",
  }),
  win: Schema.NullOr(Schema.Number).annotate({
    description: "Your chance of winning the category by the week's end; None where the week is not forecast.",
  }),
}).annotate({
  identifier: "CategoryLine",
  description: "One scoring category of a category league's week: each side's figure, and who leads it.",
})

export type CategoryLine = typeof CategoryLine.Type

/** Which day of a week a page shows, where a lineup is set day by day, and the week's days to page through. */
export const DayRange = Schema.Struct({
  day: IsoDate,
  first: IsoDate,
  last: IsoDate,
  today: Schema.NullOr(IsoDate).annotate({
    description: "Today on the league's clock, where it falls inside the week; None elsewhere.",
  }),
}).annotate({
  identifier: "DayRange",
  description:
    "Which day of a week a page shows, where a lineup is set day by day, and the week's days to page through.",
})

export type DayRange = typeof DayRange.Type

/** One decision about one to-do item, as the page sends it. */
export const ItemDecision = Schema.Struct({
  key: Schema.String.check(Schema.isMinLength(1)),
  decision: Schema.Literals(["dismiss", "snooze", "restore"]),
  fingerprint: Schema.optionalKey(
    Schema.String.annotate({ description: "For dismiss: the item as it read when dismissed." }),
  ),
  until: Schema.optionalKey(
    Schema.NullOr(Instant).annotate({ description: "For snooze: when it comes back, with its offset." }),
  ),
}).annotate({ identifier: "ItemDecision", description: "One decision about one to-do item, as the page sends it." })

export type ItemDecision = typeof ItemDecision.Type

/** One recommended action on one player, as the model judged it. */
export const Move = Schema.Struct({
  action: MoveAction,
  player: Schema.String,
  position: Schema.String,
  team: Schema.String,
  metric: Schema.String,
  rationale: Schema.String,
  replaces: Schema.String,
  replaces_rationale: Schema.String,
  title: Schema.String.annotate({
    description:
      "The move as an instruction, the way a to-do item words its own: 'Add Warren, drop Johnson'.\n\nWritten here, once, so a page and a terminal phrase a move alike.",
  }),
}).annotate({
  identifier: "Move",
  description:
    "One recommended action on one player, as the model judged it.\n\nHow the model is asked to fill each field is `MoveAnswer`'s, in\n`application/formats.py`; this is what a report keeps and a page shows.",
})

export type Move = typeof Move.Type

/** One place in a lineup, or one player on a bench. */
export const Spot = Schema.Struct({
  player_id: Schema.String.annotate({ description: "Identifier this competition uses, for opening the player." }),
  slot: Schema.String.annotate({ description: "Named place in the lineup, where the competition has them." }),
  player: Schema.String,
  mark: Schema.String.annotate({
    description:
      "A role the row carries beyond its place, as the league abbreviates it — FPL's captain 'C' and vice-captain 'VC'. Shown as a chip beside the name; empty for most rows.",
  }),
  detail: Schema.String.annotate({ description: "Position, club and opponent, as that competition words it." }),
  value: Schema.String.annotate({
    description:
      "The number the row turns on, with its unit: a projection, or once his game has kicked off, what he has scored.",
  }),
  tone: Tone,
  today: Schema.String.annotate({
    description:
      "Whether he plays in the scoring period under way, where a lineup is set day by day: 'vs TOR today', '@ BOS live', 'no game today'. Empty where the competition sets lineups by the week, or it is unknown.",
  }),
  idle: Schema.Boolean.annotate({
    description: "He has no game today (`today`): a start there scores nothing until he is swapped out.",
  }),
  kickoff: Schema.NullOr(Instant).annotate({
    description:
      "When his game starts, in UTC, while it has not: the page shows it in the viewer's own zone, as the hour beside `today` where a lineup is set by the day. None once it has kicked off, and where the time is unknown.",
  }),
  scoring: Schema.NullOr(SpotScoring).annotate({
    description:
      "Which kind of number `value` is: projected before his game, live while it is on, final after. None where the competition does not say.",
  }),
  scored: Schema.String.annotate({
    description: "What he has scored, bare — empty until his game kicks off. Shown beside `projection`.",
  }),
  projection: Schema.String.annotate({
    description:
      "What he is projected, shown beside what he has scored on every row that says how it scores — the guess beside the answer, and before kickoff the only number there is.",
  }),
  games_left: Schema.NullOr(Schema.Int).annotate({
    description:
      "Games he has still to play this period: his club's left in a week played daily, one or none (a bye, a game under way) in a week played once, two in a double gameweek. None where unknown.",
  }),
  line: Schema.Array(Stat).annotate({
    description:
      "His figures in each category the league scores, in its order, where a row shows them as columns — a category week played, or his game today once it tips off. Labelled alike on every row of the side; empty for most.",
  }),
  as_of: Schema.NullOr(Instant).annotate({
    description:
      "When the platform printed his figures on this row, aware UTC, where a stored copy older than it stays fresh is all there is: the page dates them. Null for a row read fresh.",
  }),
  range: Schema.NullOr(ScoreRange).annotate({
    description: "His week's floor, median and ceiling, as the week's simulation played it; None where unranged.",
  }),
}).annotate({
  identifier: "Spot",
  description:
    'One place in a lineup, or one player on a bench.\n\nCompetition-neutral on purpose: a slot is "FLEX" in the NFL and "" in the\nPremier League, where a formation has positions but not named places, and\nboth render the same.',
})

export type Spot = typeof Spot.Type

/** One team in a matchup — yours, or the one you are playing. */
export const Side = Schema.Struct({
  name: Schema.String,
  record: Schema.String.annotate({
    description:
      "Their season record now, in the league's own terms: '7-4', '6W 1D 4L'. Empty where the league keeps none — a classic FPL table — or would not say.",
  }),
  detail: Schema.String.annotate({ description: "Anything else the league identifies a team by: 'GW12 picks'." }),
  points: Schema.String.annotate({ description: "What they have scored, or are projected to." }),
  lineup: Schema.Array(Spot),
  bench: Schema.Array(Spot),
  open_spots: Schema.Int.annotate({
    description:
      "Roster spots the team holds nobody in, outside its reserve: room to add a player without dropping one. 0 where the roster is full or the league does not say.",
  }),
  reserve: Schema.Array(Spot).annotate({
    description:
      "Players held in a slot that costs no roster spot and cannot start, such as injured reserve or taxi, in rows shaped like the bench's. Empty where the league has none.",
  }),
  starts_left: Schema.NullOr(Schema.Int).annotate({
    description:
      "The games this side's lineups can still start this period, where a lineup is set day by day: each day, only as many of its players with a game as the league's slots can seat. None where the rows' `games_left` are the count.",
  }),
}).annotate({ identifier: "Side", description: "One team in a matchup — yours, or the one you are playing." })

export type Side = typeof Side.Type

/** Which week a page shows, the week being played, and how far either way the season can be browsed. */
export const WeekRange = Schema.Struct({
  week: Schema.Int,
  current: Schema.Int,
  first: Schema.Int,
  last: Schema.Int,
}).annotate({
  identifier: "WeekRange",
  description: "Which week a page shows, the week being played, and how far either way the season can be browsed.",
})

export type WeekRange = typeof WeekRange.Type

/** How a settled week ended for you, as figures rather than a headline's words: who won, and by what. */
export const WeekResult = Schema.Struct({
  outcome: Outcome,
  margin: Schema.NullOr(Schema.Number).annotate({
    description: "Points for less points against, in a week won on points; None in a categories one.",
  }),
  won: Schema.NullOr(Schema.Int).annotate({
    description: "Categories won, in a week won on categories; None otherwise.",
  }),
  lost: Schema.NullOr(Schema.Int).annotate({ description: "Categories lost, the same way." }),
  tied: Schema.NullOr(Schema.Int).annotate({ description: "Categories level, the same way." }),
}).annotate({
  identifier: "WeekResult",
  description:
    'How a settled week ended for you, as figures rather than a headline\'s words: who won, and by what.\n\nA points week carries its `margin`; a categories week its tally of categories. A page words it ("W by 12",\n"L 3-6"), so no figure is read back out of a sentence.',
})

export type WeekResult = typeof WeekResult.Type

/** Where a team stands, with no analysis in it. */
export const Summary = Schema.Struct({
  headline: Schema.Array(Stat),
  mine: Schema.NullOr(Side),
  opponent: Schema.NullOr(Side),
  actions: Schema.NullOr(Schema.Array(Action)),
  budget: Schema.Array(MoveBudget).annotate({
    description: "What the league rations the to-do list's adds and transfers by: empty where it rations none.",
  }),
  fixtures: Schema.Array(Stat),
  boosts: Schema.NullOr(StatGroup).annotate({
    description:
      "One-time advantages the manager can spend, and what has become of each — carrying its own title, because the league names them: FPL calls them chips. None in a competition that has no such thing.",
  }),
  window: Schema.String.annotate({
    description:
      "When this week actually is, already formatted — 'Week 1 · Sep 11-15', 'GW 2 · deadline Sat 22 Aug 10:30'. A week with no dates on it is a number.",
  }),
  categories: Schema.Array(CategoryLine).annotate({
    description:
      "A category league's head-to-head, one line per category, in the league's order. Empty in a points league, and in a week with no opponent.",
  }),
  contest: Schema.NullOr(Contest).annotate({
    description:
      "The week as margins — one per category, or one of points — with the moves that turn them. None where the week is not forecast.",
  }),
  weeks: Schema.NullOr(WeekRange).annotate({
    description:
      "Where this week sits in the season, for paging to another. None in a competition that shows only the week being played.",
  }),
  result: Schema.NullOr(WeekResult).annotate({
    description: "How the week ended for you, once it is settled; None before then, and in a week with no opponent.",
  }),
  bracket: Schema.NullOr(BracketSpot).annotate({
    description:
      "Where you stand in the playoff bracket this week, where the league pairs its playoffs by one: None in the regular season, and in a competition that has no bracket.",
  }),
  days: Schema.NullOr(DayRange).annotate({
    description:
      "Which day of the week this shows, where it shows one day of a lineup set day by day: its rows are that day's slots and lines, and its categories that day's totals. None for a whole week.",
  }),
}).annotate({
  identifier: "Summary",
  description:
    "Where a team stands, with no analysis in it.\n\nEverything here is read or computed from league state, so it is available\nthe moment a page opens rather than after a model has answered.",
})

export type Summary = typeof Summary.Type
