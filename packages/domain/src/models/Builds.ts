import { Schema } from "effect"
import { Outcome } from "./League"

export const BuildChangeKind = Schema.Literals(["add", "sell", "drop", "buy"])

export type BuildChangeKind = typeof BuildChangeKind.Type

export const ChancesFrom = Schema.Literals(["forecast", "season"])

export type ChancesFrom = typeof ChancesFrom.Type

/** The categories given up: weighed at nought by every ranking that reads categories, the rest at one. */
export const Build = Schema.Struct({
  punted: Schema.optionalKey(
    Schema.Array(Schema.String).annotate({
      description: "The categories given up, by the league's name for each, in its order.",
    }),
  ),
}).annotate({
  identifier: "Build",
  description: "The categories given up: weighed at nought by every ranking that reads categories, the rest at one.",
})

export type Build = typeof Build.Type

/** One player a build moves: a free agent who climbs the wire under it, one of yours whose value it drops, or one of theirs a trade of him brings in. */
export const BuildChange = Schema.Struct({
  kind: BuildChangeKind,
  player_id: Schema.String,
  name: Schema.String,
  places: Schema.Int.annotate({ description: "For an add, the places he climbs on the wire ranked by your needs." }),
  categories: Schema.Array(Schema.String).annotate({
    description:
      "For an add, the kept needs he helps, most first; to sell or drop, the punted categories his value rests on; to buy, the kept categories the trade lifts most.",
  }),
  team: Schema.String.annotate({ description: "For a buy, the team he would come from; empty otherwise." }),
  team_id: Schema.String.annotate({ description: "That team's id, whose roster a kept buy is checked against." }),
  gives: Schema.String.annotate({ description: "For a buy, who of yours the trade gives: the player to sell." }),
}).annotate({
  identifier: "BuildChange",
  description:
    "One player a build moves: a free agent who climbs the wire under it, one of yours whose value it drops, or\none of theirs a trade of him brings in.",
})

export type BuildChange = typeof BuildChange.Type

/** The trade a build points to: one of yours to sell for one of theirs, priced under it. Its own read, a trade search being seconds where the plan is not. */
export const BuildBuys = Schema.Struct({
  buys: Schema.Array(BuildChange).annotate({
    description: "At most one; none for no punt, nobody to sell, or no trade worth offering.",
  }),
}).annotate({
  identifier: "BuildBuys",
  description:
    "The trade a build points to: one of yours to sell for one of theirs, priced under it. Its own read, a trade\nsearch being seconds where the plan is not.",
})

export type BuildBuys = typeof BuildBuys.Type

/** How well the roster as it stands fits one build: the categories it takes a week among those it keeps. */
export const BuildFit = Schema.Struct({
  punted: Schema.Array(Schema.String).annotate({ description: "The categories the build gives up; none for no punt." }),
  wins: Schema.Number.annotate({ description: "Categories you expect to take a week among those kept." }),
  kept: Schema.Int.annotate({ description: "The categories the build keeps: what `wins` is out of." }),
  rate: Schema.Number.annotate({
    description: "`wins` over `kept`: the share of the kept categories you take a week.",
  }),
}).annotate({
  identifier: "BuildFit",
  description: "How well the roster as it stands fits one build: the categories it takes a week among those it keeps.",
})

export type BuildFit = typeof BuildFit.Type

/** A category league's build: the one chosen, the builds the roster fits best, and what the chosen one changes. */
export const BuildPlan = Schema.Struct({
  categories: Schema.Array(Schema.String).annotate({
    description: "The league's categories, in its order: what a build can punt.",
  }),
  build: Build.annotate({ description: "The build chosen for the league; none punted by default." }),
  fits: Schema.Array(BuildFit).annotate({ description: "The builds the roster fits best, best first." }),
  source: ChancesFrom.annotate({ description: "What the fits are read from." }),
  changes: Schema.Array(BuildChange).annotate({
    description: "What the chosen build moves: adds first, then sells; none for no punt.",
  }),
}).annotate({
  identifier: "BuildPlan",
  description:
    "A category league's build: the one chosen, the builds the roster fits best, and what the chosen one changes.\n\nEmpty in a points league: no categories, no build.",
})

export type BuildPlan = typeof BuildPlan.Type

/** One category over the season so far: the weeks you took it, lost it, and split it. */
export const CategoryRecord = Schema.Struct({
  name: Schema.String,
  won: Schema.Int,
  lost: Schema.Int,
  tied: Schema.Int,
}).annotate({
  identifier: "CategoryRecord",
  description: "One category over the season so far: the weeks you took it, lost it, and split it.",
})

export type CategoryRecord = typeof CategoryRecord.Type

/** One settled week of your season, category by category. */
export const ProfileWeek = Schema.Struct({
  week: Schema.Int,
  label: Schema.String.annotate({ description: "What the league calls the week: 'Week 3'." }),
  results: Schema.Record(Schema.String, Outcome).annotate({
    description: "How each category ended for you, by name, in the league's order.",
  }),
}).annotate({ identifier: "ProfileWeek", description: "One settled week of your season, category by category." })

export type ProfileWeek = typeof ProfileWeek.Type

/** Every settled week of your season against every category, and each category's record over them. */
export const CategoryProfile = Schema.Struct({
  weeks: Schema.Array(ProfileWeek).annotate({ description: "Each settled week, in order." }),
  totals: Schema.Array(CategoryRecord).annotate({
    description: "Each category over those weeks, in the league's order.",
  }),
}).annotate({
  identifier: "CategoryProfile",
  description:
    "Every settled week of your season against every category, and each category's record over them.\n\nThe evidence for a build: losing FG% five weeks in six is punting it by accident. Empty in a points league,\nand before any week is settled.",
})

export type CategoryProfile = typeof CategoryProfile.Type
