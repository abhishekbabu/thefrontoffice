import { Schema } from "effect"
import { Instant } from "./Time"
import { ActivityRow } from "./Activity"
import { ClaimWindow } from "./Claims"
import { ScoreRange } from "./Ranges"
import { ExpectedReturn, RoleDependence } from "./Roles"
import { PlayoffRun } from "./Season"
import { MarketRead } from "./TradeValue"
import { Better, Stat, Tone } from "./Values"

export const ColumnRole = Schema.Literals(["player", "status", "slot", "opponent", "market", "games", "value"])

export type ColumnRole = typeof ColumnRole.Type

export const Lineup = Schema.Literals(["starter", "bench", "reserve"])

export type Lineup = typeof Lineup.Type

export const Pickup = Schema.Literals(["streamer", "keeper"])

export type Pickup = typeof Pickup.Type

/** The newest story about a player: what it says, where to read it, and when, so its age reads. */
export const Headline = Schema.Struct({
  text: Schema.String,
  url: Schema.String,
  published: Instant.annotate({ description: "When it was published, aware UTC." }),
}).annotate({
  identifier: "Headline",
  description: "The newest story about a player: what it says, where to read it, and when, so its age reads.",
})

export type Headline = typeof Headline.Type

/** A player as a row in a roster table. */
export const PlayerCard = Schema.Struct({
  player_id: Schema.String,
  club: Schema.String.annotate({
    description: "His club, abbreviated as the platform does, whatever a column calls it: what a club filter reads.",
  }),
  columns: Schema.Record(Schema.String, Schema.String),
  values: Schema.Record(Schema.String, Schema.Number).annotate({
    description:
      "The number behind a formatted column, for the columns that have one — 'Price' reads '£15.5m' and sorts as 15.5. Sorting the string instead puts £9.0m above £15.5m, and parsing it back means teaching every client each competition's units.",
  }),
  ruled_out: Schema.Boolean.annotate({
    description:
      "Whether his status means he will not play, rather than that he might not — decided by the provider, which knows its platform's words for it.",
  }),
  notes: Schema.Record(Schema.String, Schema.String).annotate({
    description:
      "A cell's fuller reading, by column, where the cell abbreviates it — 'Bowers Q' reads 'Without Brock Bowers (TE, Q): 6.10/game in 3 games · 8.60 with'. Shown as its tooltip.",
  }),
  tones: Schema.Record(Schema.String, Tone).annotate({
    description:
      "A cell's tone, by column, where it has one other than neutral — an Opponent cell good against a soft defense. The cell's text says the same, for anyone who cannot see the color.",
  }),
  lineup: Schema.NullOr(Lineup).annotate({
    description:
      "Where his manager's lineup has him: starting, on the bench, or in a reserve slot (IR, IL) that costs no roster spot. Null off a roster, or where the platform does not say.",
  }),
  folded: Schema.Array(Schema.String).annotate({
    description:
      "Columns a compact table may tuck behind a toggle: the per-stat figures a headline column already weighs, such as a category league's nine categories beside its Value. Empty where every column leads.",
  }),
  folded_over: Schema.String.annotate({
    description:
      "What the `folded` figures cover, as a heading says it: 'Last 30 days, a game'. Their window differs from the drawer's season line, so a table says which it shows. Empty where nothing is folded.",
  }),
  expected_return: Schema.NullOr(ExpectedReturn).annotate({
    description: "When he is due back, as the injury source estimates it; null for a player it does not list as hurt.",
  }),
  market: Schema.NullOr(MarketRead).annotate({
    description:
      "Whether his price is one to sell high, hold or buy low, and the figures it rests on; null where too few games are read.",
  }),
  dependence: Schema.NullOr(RoleDependence).annotate({
    description: "The teammate his numbers hang on most, where one is hurt or lately sat out: his row's chip.",
  }),
  dependences: Schema.Array(RoleDependence).annotate({
    description: "Every teammate his numbers hang on, `dependence` first: what a calendar of returns lists him under.",
  }),
  pickup: Schema.NullOr(Pickup).annotate({
    description:
      "On the wire: whether an add of him would be a streamer or a keeper, by the rule the to-do list's pickups follow (`pickups.term`); null off the wire, or where his value cannot be read.",
  }),
  claim: Schema.NullOr(ClaimWindow).annotate({
    description: "On the wire: when a claim on him clears and the games it misses, where he is on waivers.",
  }),
  this_week: Schema.NullOr(Stat).annotate({
    description:
      "On the wire, where a week is one game or a gameweek's fixtures: whether he plays and what he is projected for — 'vs BUF' and '12.4 proj', 'Bye', 'Double' and '9.2 xP' — toned warning where he plays nothing and good for a double. Null where the competition says it in its columns (games left, value) instead.",
  }),
  standing: Schema.Record(Schema.String, Schema.Number).annotate({
    description:
      "On the wire and on a roster: how far he sits from the week's pool in each category the league scores, in the pool's spread and signed so more helps — a percentage by its impact on a team's rate (his rate's gap to the pool's, times his attempts a game), so a high rate on few shots does not outrank a good one on many. Empty where the competition reads none; a ranking by your needs then reads the column's own figure.",
  }),
  helps: Schema.Array(Schema.String).annotate({
    description:
      "On a wire ranked by your needs ('needs'): the categories, or positions, you are short of that he gives more of than the rest of it, most first. Empty otherwise.",
  }),
  as_of: Schema.NullOr(Instant).annotate({
    description:
      "When the platform printed the figures on this row, aware UTC, where a stored copy older than it stays fresh is all there is: the page dates them. Null for a row read fresh.",
  }),
  range: Schema.NullOr(ScoreRange).annotate({
    description:
      "On the wire: his week's floor, median and ceiling, started at his best, as the week's simulation played it. Null where the page was not simulated, or he could not start.",
  }),
  roles: Schema.Record(Schema.String, ColumnRole).annotate({
    description: "The columns a table renders as more than text, by what they hold — so no client matches names.",
  }),
}).annotate({
  identifier: "PlayerCard",
  description:
    "A player as a row in a roster table.\n\n`columns` is the competition's own vocabulary — the Premier League sends\nPrice and xPts, the NFL sends Slot — so a client renders whatever keys\narrive rather than being taught each one. What sits beside it is what a\ntable needs and a column should not be: an identifier to open, and whether\nhe will play.",
})

export type PlayerCard = typeof PlayerCard.Type

/** How one source's projections of a player held up over his recent games: what his projection is read with. */
export const ProjectionRecord = Schema.Struct({
  source: Schema.String.annotate({ description: "Whose projections: 'Sleeper'." }),
  games: Schema.Int.annotate({ description: "His recent games the source projected, the record is read over." }),
  miss: Schema.Number.annotate({
    description: "How far his score fell from the projection, either way, a game: in points.",
  }),
  lean: Schema.Number.annotate({
    description: "His points over those games against what was projected, less one: +0.12 ran 12% over.",
  }),
}).annotate({
  identifier: "ProjectionRecord",
  description:
    "How one source's projections of a player held up over his recent games: what his projection is read with.",
})

export type ProjectionRecord = typeof ProjectionRecord.Type

/** A handful of related figures under a heading. */
export const StatGroup = Schema.Struct({
  title: Schema.String,
  stats: Schema.Array(Stat),
  note: Schema.String.annotate({ description: "What the heading says about the group as a whole: '2 available'." }),
  tab: Schema.String.annotate({
    description: "Which of a player drawer's tabs it sits in, by the tab's name; empty for the first.",
  }),
}).annotate({
  identifier: "StatGroup",
  description:
    'A handful of related figures under a heading.\n\nTwenty numbers in one list is a wall; the same twenty under "This week",\n"Season" and "Set pieces" can be read without looking for anything.',
})

export type StatGroup = typeof StatGroup.Type

/** One line of a table across every column: a measure over the periods, or a game over the measures. */
export const StatRow = Schema.Struct({
  label: Schema.String,
  values: Schema.Array(Schema.String).annotate({
    description:
      "One per column, in the same order. 'N/A' where that column has no answer — distinct from '0', which is an answer.",
  }),
  tone: Tone,
  better: Schema.NullOr(Better).annotate({ description: "Which way this measure improves; null where it does not." }),
  best: Schema.Array(Schema.Int).annotate({
    description:
      "The cells holding the best figure, by index — set only on a comparison, and only where at least two figures compare and they differ.",
  }),
}).annotate({
  identifier: "StatRow",
  description: "One line of a table across every column: a measure over the periods, or a game over the measures.",
})

export type StatRow = typeof StatRow.Type

/** Figures on a grid, so they can be read across as well as down. */
export const StatTable = Schema.Struct({
  title: Schema.String,
  tab: Schema.String.annotate({
    description: "Which of a player drawer's tabs it sits in, by the tab's name; empty for the first.",
  }),
  columns: Schema.Array(Schema.String).annotate({
    description:
      "Column headings, the subject first: periods newest first, ['2026/27', '2025/26'], or measures, ['Pts', 'Snaps', 'Car'].",
  }),
  rows: Schema.Array(StatRow),
  absent: Schema.String.annotate({
    description: "What a cell reads where its column has no answer, so a client can tell it from a figure.",
  }),
}).annotate({
  identifier: "StatTable",
  description:
    "Figures on a grid, so they can be read across as well as down.\n\nA stack of per-season groups makes you hold last year's goals in your head\nwhile you scroll to this year's. A table puts them on one line, which is\nthe whole reason anybody looks at more than one season — and a game log is\nthe same grid turned the other way, a game to a row and a measure to a column.",
})

export type StatTable = typeof StatTable.Type

/** Everything worth knowing about one player, on demand. */
export const PlayerDetail = Schema.Struct({
  player_id: Schema.String,
  name: Schema.String,
  position: Schema.String,
  team: Schema.String.annotate({ description: "The club as a table spells it: 'DET', 'TOT'." }),
  team_name: Schema.String.annotate({
    description:
      "The same club in full — 'Detroit Lions', 'Tottenham Hotspur'. A drawer has room for the name a person would say, where a column has room for three letters. Empty falls back to `team` rather than leaving the line blank.",
  }),
  team_logo_url: Schema.String.annotate({
    description: "The club's crest on the platform's own CDN, or empty where it has none.",
  }),
  headline: Schema.String.annotate({
    description:
      "The one figure this player is judged on, bare — '22.3', not '22.3 proj pts'. Empty when there is none, which is not the same as zero.",
  }),
  headline_label: Schema.String.annotate({
    description:
      "What that figure is: 'projected this week', 'xPts this week'. When `headline` is empty this stands alone and says why there is no figure, so it reads as a sentence rather than as a number that failed to arrive.",
  }),
  note: Schema.String.annotate({
    description:
      "Injury or availability news, in words — 'Out', 'Questionable', FPL's own sentence — never a platform's bare code, which alone in a header reads as a figure ('O' as zero).",
  }),
  note_date: Schema.String.annotate({
    description:
      "The day `note` was published or last updated, as '22 Nov', so an old note reads as old; empty where its source gives no time.",
  }),
  url: Schema.String.annotate({ description: "This player on the platform's own site, where one exists." }),
  image_url: Schema.String.annotate({
    description:
      "Portrait on the platform's own CDN, or empty where that competition has none. A URL rather than bytes: it is the client that has a cache for it.",
  }),
  expected_return: Schema.NullOr(ExpectedReturn).annotate({
    description: "When he is due back, as the injury source estimates it; null for a player it does not list as hurt.",
  }),
  dependences: Schema.Array(RoleDependence).annotate({
    description: "Each teammate his numbers hang on, the one that matters most first; empty where none is hurt or out.",
  }),
  tone: Tone,
  rank: Schema.String.annotate({
    description: "Where he ranks at his position this season: 'WR12'. Empty before he has played.",
  }),
  track_record: Schema.Array(ProjectionRecord).annotate({
    description: "Each projection source's recent record on him, where past projections were kept: empty otherwise.",
  }),
  market: Schema.NullOr(MarketRead).annotate({
    description: "The call on his price, as his roster row makes it; null for a player nobody holds or too few games.",
  }),
  available: Schema.Boolean.annotate({
    description: "Whether nobody in this league holds him, so he can be added or claimed; false where unknown.",
  }),
  owner: Schema.String.annotate({
    description:
      "Whose roster he is on in this league — a team's name, or 'Free agent'. Empty where the league has no such thing, as in FPL, where any number of managers can hold one player.",
  }),
  owner_id: Schema.String.annotate({
    description:
      "The team holding him by the platform's identifier, as a table row carries it; empty for nobody's or where unknown.",
  }),
  playoff_run: Schema.NullOr(PlayoffRun).annotate({
    description: "His club's schedule over the league's playoff periods left; None where none is left or read.",
  }),
  tabs: Schema.Array(Schema.String).annotate({
    description:
      "The drawer's tabs in the order shown, by the names its groups and tables carry. Empty is one page of everything, in the order sent.",
  }),
  groups: Schema.Array(StatGroup),
  tables: Schema.Array(StatTable).annotate({
    description: "Comparisons across periods, which a list of groups cannot show.",
  }),
  moves: Schema.Array(ActivityRow).annotate({
    description: "Each league move he was part of, oldest first, as the league's activity shows it.",
  }),
  moves_tab: Schema.String.annotate({ description: "Which tab his moves sit in, by name; empty for the first." }),
  latest: Schema.NullOr(Headline).annotate({
    description:
      "His newest headline, shown under the verdict; null where none was read here. Where his news is a deferred tab, that tab's answer carries it.",
  }),
  news_tab: Schema.String.annotate({
    description: "Which tab his news sits in, by name; empty where he has no news tab.",
  }),
  deferred: Schema.Array(Schema.String).annotate({
    description:
      "Tabs whose sections are read only when opened, each from the player's tab route: they cost a request the rest of the drawer does not. Offered whether or not they turn out to hold anything.",
  }),
}).annotate({
  identifier: "PlayerDetail",
  description:
    "Everything worth knowing about one player, on demand.\n\nFetched when someone asks rather than carried by every row: the interesting\nnumbers differ per competition and there are a dozen of them, which is a table\nnobody can read attached to a payload nobody needs.",
})

export type PlayerDetail = typeof PlayerDetail.Type

/** Players side by side: who each is, and the figures they share on one grid. */
export const PlayerComparison = Schema.Struct({
  players: Schema.Array(PlayerDetail).annotate({
    description: "Each player's header, in the order asked: name, club, the one figure, owner. No groups or tables.",
  }),
  tables: Schema.Array(StatTable).annotate({
    description:
      "One per heading the measures came under — 'Week 11', 'Projected line', '2026 season' — each a row per measure and a column per player, in the order of `players`.",
  }),
}).annotate({
  identifier: "PlayerComparison",
  description: "Players side by side: who each is, and the figures they share on one grid.",
})

export type PlayerComparison = typeof PlayerComparison.Type

/** A player found by name, enough to tell him from another and to open him. */
export const PlayerRef = Schema.Struct({
  player_id: Schema.String,
  name: Schema.String,
  detail: Schema.String.annotate({ description: "Position, club and owner: 'WR · DAL · Rival'." }),
}).annotate({
  identifier: "PlayerRef",
  description: "A player found by name, enough to tell him from another and to open him.",
})

export type PlayerRef = typeof PlayerRef.Type

/** Marking one player untouchable, or clearing the mark, as the page sends it. */
export const UntouchableMark = Schema.Struct({
  player_id: Schema.String.check(Schema.isMinLength(1)),
  untouchable: Schema.Boolean,
}).annotate({
  identifier: "UntouchableMark",
  description: "Marking one player untouchable, or clearing the mark, as the page sends it.",
})

export type UntouchableMark = typeof UntouchableMark.Type

/** The players on your roster you will not let go, in one league, by id. */
export const Untouchables = Schema.Struct({
  player_ids: Schema.Array(Schema.String),
}).annotate({
  identifier: "Untouchables",
  description:
    "The players on your roster you will not let go, in one league, by id.\n\nThe manager's own judgement, which no figure here can overrule: none of\nthem is ever named as a drop, given away in a trade idea, or sold.",
})

export type Untouchables = typeof Untouchables.Type
