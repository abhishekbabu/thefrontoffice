import { Schema } from "effect"
import { MoveBudget } from "./Moves"
import { Action } from "./Week"

/** One league's to-do item, with the league it belongs to, so a page can open it there. */
export const InboxItem = Schema.Struct({
  key: Schema.String.annotate({ description: "The competition's registry key: 'nfl-sleeper'." }),
  league_id: Schema.String,
  league: Schema.String.annotate({ description: "The league's name, as its own platform calls it." }),
  action: Action,
}).annotate({
  identifier: "InboxItem",
  description: "One league's to-do item, with the league it belongs to, so a page can open it there.",
})

export type InboxItem = typeof InboxItem.Type

/** Pin a league, or take its pin off. */
export const LeaguePin = Schema.Struct({
  key: Schema.String.annotate({ description: "The competition's registry key: 'nba-yahoo'." }),
  league_id: Schema.String.check(Schema.isMinLength(1)),
  pinned: Schema.Boolean,
}).annotate({ identifier: "LeaguePin", description: "Pin a league, or take its pin off." })

export type LeaguePin = typeof LeaguePin.Type

/** Where the manager stands in one league, in a line: what the league switcher says beside its name. */
export const LeagueStatus = Schema.Struct({
  key: Schema.String.annotate({ description: "The competition's registry key: 'nfl-sleeper'." }),
  league_id: Schema.String,
  league: Schema.String.annotate({ description: "The league's name, as its own platform calls it." }),
  record: Schema.String.annotate({
    description: "Your season record, in the league's own terms; empty where it keeps none.",
  }),
  win: Schema.NullOr(Schema.Number).annotate({
    description: "Your chance of winning this week; None where it is not forecast.",
  }),
  detail: Schema.String.annotate({ description: "What the league lists beside its name: format, rank, team count." }),
  url: Schema.String.annotate({ description: "The league on its own platform; empty where it has no page." }),
  public: Schema.Boolean.annotate({ description: "Open to anybody, played among strangers." }),
  pinned: Schema.Boolean.annotate({ description: "Pinned by the manager, to head every list of leagues." }),
  window: Schema.String.annotate({ description: "The week being played, as its page heads it: 'Week 7 · Dec 1-7'." }),
  opponent: Schema.String.annotate({ description: "Who you play this week; empty where nobody is." }),
  race: Schema.String.annotate({
    description: "Your playoff race in a line, where this week's results can settle it: 'You clinch with a win'.",
  }),
  budget: Schema.Array(MoveBudget).annotate({
    description: "What is left of the moves the league rations; empty where it rations none.",
  }),
  stream: Schema.NullOr(Action).annotate({
    description:
      "The week's best add, as its to-do list ranks them: who comes in, who goes, what he adds and whether he streams or is kept. None where the league offers no add this week.",
  }),
}).annotate({
  identifier: "LeagueStatus",
  description: "Where the manager stands in one league, in a line: what the league switcher says beside its name.",
})

export type LeagueStatus = typeof LeagueStatus.Type

/** A league the manager pinned to head every list of leagues, by competition and id. */
export const PinnedLeague = Schema.Struct({
  key: Schema.String.annotate({ description: "The competition's registry key: 'nba-yahoo'." }),
  league_id: Schema.String.check(Schema.isMinLength(1)),
}).annotate({
  identifier: "PinnedLeague",
  description: "A league the manager pinned to head every list of leagues, by competition and id.",
})

export type PinnedLeague = typeof PinnedLeague.Type

/** Every league pinned, in the order pinned. */
export const PinnedLeagues = Schema.Struct({
  leagues: Schema.Array(PinnedLeague),
}).annotate({ identifier: "PinnedLeagues", description: "Every league pinned, in the order pinned." })

export type PinnedLeagues = typeof PinnedLeagues.Type
