import { Html } from "@effect/ui/html";
import { Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { LeagueHeader } from "@/components/league/page-header";
import { BenchCard } from "@/components/league/season/benched";
import { LeagueLuck } from "@/components/league/season/league-luck";
import { LuckSummary } from "@/components/league/season/luck";
import { Empty, QueryState } from "@/components/ui/state";
import { GetLuck } from "@/lib/queries/luck";
import { AppRoute } from "@/lib/route";
import type { Competition, League } from "@/lib/types";
import { wire } from "@/lib/wire";

/**
 * The season played: was it you, the schedule, or your lineup?
 *
 * The answer first — lucky or unlucky, your record beside your all-play — with
 * the strip it rests on, then what your lineups left on the bench, then every
 * team's luck behind an expand. Offered only where the season can be read for
 * luck (`reads_luck`); each card shows only what the league fills.
 */
export const SeasonPanel = Html.component({
  name: "SeasonPanel",
  props: Schema.Struct({ competition: wire<Competition>(), league: wire<League>(), route: AppRoute }),
  model: Schema.Null,
  message: Schema.Never,
  queries: {
    luck: {
      query: GetLuck,
      args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id }),
    },
  },
}).make({
  init: () => null,
  update: {},
  view: (h) => {
    const { competition, league } = h.props;
    const luck = Option.getOrUndefined(AsyncResult.value(h.queries.luck));

    return h.div.class("contents").children(
      LeagueHeader(h, { competition, league, tab: "season" }),
      QueryState(h, h.queries.luck, { lines: 4 }),
      luck !== undefined && luck.weeks === 0 && Empty(h, { title: "No week settled yet" }),
      luck !== undefined &&
        luck.weeks > 0 &&
        h.div
          .class("flex flex-col gap-4 p-5 max-md:p-4")
          .children(LuckSummary(h, { luck }), BenchCard(h, { luck }), LeagueLuck(h, { luck })),
    );
  },
});
