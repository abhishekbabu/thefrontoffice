import { Html } from "@effect/ui/html";
import { Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { BuildCard } from "@/components/league/builds/build";
import { CategoryProfile } from "@/components/league/builds/profile";
import { LeagueHeader } from "@/components/league/page-header";
import { BenchCard } from "@/components/league/season/benched";
import { CostCard } from "@/components/league/season/costs";
import { LeagueLuck } from "@/components/league/season/league-luck";
import { LuckSummary } from "@/components/league/season/luck";
import { RaceSection } from "@/components/league/season/race";
import { Empty, Loading, QueryState } from "@/components/ui/state";
import { GetBuild, GetProfile } from "@/lib/queries/builds";
import { GetLuck, GetRace } from "@/lib/queries/luck";
import { AppRoute } from "@/lib/route";
import type { Competition, League } from "@/lib/types";
import { wire } from "@/lib/wire";

/**
 * The season: where your playoff place stands, and was the season played you, the schedule, or your lineup?
 *
 * The race first, where the league has one (`reads_race`): what this week's results clinch or end, yours in a line.
 * Then the luck — lucky or unlucky, your record beside your all-play — with the strip it rests on, then what your lineups left on the bench, then every
 * team's luck behind an expand. In a category league, the build the roster
 * fits and each category's season follow. Offered only where the season can be read for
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
    // The race, where the league has one: read here, so the page draws once it and the luck below have both answered
    // rather than the luck being pushed down by the race arriving above it.
    race: {
      query: GetRace,
      args: ({ props }) => (props.competition.reads_race ? { competition: props.competition.key, league: props.league.league_id } : undefined),
    },
    // The build's and the weeks' own reads, the cards' own: watched here only to hold the cards back until all four
    // have answered, so a card answering first is not pushed down the page by the one above it arriving.
    build: { query: GetBuild, args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id }) },
    profile: { query: GetProfile, args: ({ props }) => ({ competition: props.competition.key, league: props.league.league_id }) },
  },
}).make({
  init: () => null,
  update: {},
  view: (h) => {
    const { competition, league } = h.props;
    const luck = Option.getOrUndefined(AsyncResult.value(h.queries.luck));

    const settled =
      !AsyncResult.isInitial(h.queries.luck) &&
      !AsyncResult.isInitial(h.queries.build) &&
      !AsyncResult.isInitial(h.queries.profile) &&
      (!competition.reads_race || !AsyncResult.isInitial(h.queries.race));

    return h.div.class("contents").children(
      LeagueHeader(h, { competition, league, tab: "season" }),
      settled && competition.reads_race && RaceSection(h, h.queries.race),
      settled ? QueryState(h, h.queries.luck, { lines: 4 }) : Loading(h, { lines: 4 }),
      settled && luck !== undefined && luck.weeks === 0 && Empty(h, { title: "No week settled yet" }),
      settled &&
        luck !== undefined &&
        luck.weeks > 0 &&
        h.div
          .class("flex flex-col gap-4 p-5 max-md:p-4")
          .children(LuckSummary(h, { luck }), BenchCard(h, { luck }), CostCard(h, { luck }), LeagueLuck(h, { luck })),
      // A category league's build, then the weeks behind it: each shows nothing in a points league, and the build
      // needs no settled week to fit, so both sit outside the luck block.
      settled &&
        h.div
        .class("flex flex-col gap-4 px-5 pb-5 empty:hidden max-md:px-4")
        .children(
          BuildCard(h, { key: "build", props: { competition: competition.key, league: league.league_id } }),
          CategoryProfile(h, { key: "profile", props: { competition: competition.key, league: league.league_id } }),
        ),
    );
  },
});
