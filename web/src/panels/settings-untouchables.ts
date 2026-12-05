/**
 * Settings' untouchables: every configured league's, in one place.
 *
 * A player is marked from his drawer, one at a time and one league at a
 * time; here every league's marks are read and changed together. A
 * competition whose leagues all play one squad (FPL) keeps one list, so it is
 * shown once, under its first league.
 */
import { Html } from "@effect/ui/html";
import { Cause, Option, Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { UntouchableToggle } from "@/components/league/untouchable";
import { ListCard, ListRow } from "@/components/ui/list";
import { Disclosure } from "@/components/ui/overlays/disclosure";
import { CardNote } from "@/components/ui/state";
import { ListCompetitions, ListLeagues } from "@/lib/queries/app";
import { GetRoster, GetUntouchables } from "@/lib/queries/teams";
import type { Competition, League, PlayerCard } from "@/lib/types";

/** The leagues whose untouchables are listed: each league, or a squad's first where one squad plays them all. */
export function listed(competition: Competition, leagues: readonly League[]): readonly League[] {
  return competition.one_squad ? leagues.slice(0, 1) : leagues;
}

/** Every configured competition's leagues, each with its untouchables. */
export const Untouchables = Html.component({
  name: "Untouchables",
  model: Schema.Null,
  message: Schema.Never,
  queries: {
    competitions: { query: ListCompetitions, args: () => ({}) },
    leagues: {
      queryMany: ListLeagues,
      args: ({ queries }) =>
        AsyncResult.isSuccess(queries.competitions)
          ? queries.competitions.value
              .filter((competition) => competition.configured && !competition.blocked)
              .map((competition) => ({ competition: competition.key }))
          : [],
    },
  },
}).make({
  init: () => null,
  update: ($) => $.model,
  view: (h) => {
    const competitions = AsyncResult.isSuccess(h.queries.competitions)
      ? h.queries.competitions.value.filter((competition) => competition.configured && !competition.blocked)
      : [];

    const cards = competitions.flatMap((competition) => {
      const result = Option.match(h.queries.leagues.get({ competition: competition.key }), {
        onNone: () => AsyncResult.initial(),
        onSome: (entry) => entry.result,
      });

      if (!AsyncResult.isSuccess(result)) return [];

      return listed(competition, result.value).map((league) =>
        LeagueUntouchables(h, {
          key: `${competition.key}/${league.league_id}`,
          props: {
            competition: competition.key,
            league: league.league_id,
            title: competition.one_squad ? `${competition.label} · every league` : `${competition.label} · ${league.name}`,
          },
        }),
      );
    });

    return h.div.class("flex flex-col gap-3").children(cards);
  },
});

/** The name a roster card goes by: its player column. */
function nameOf(card: PlayerCard): string {
  const column = Object.keys(card.roles).find((key) => card.roles[key] === "player");

  return (column && card.columns[column]) || card.player_id;
}

/**
 * One league's untouchables, each with the lock that clears him, and the rest
 * of the roster folded under them to mark another.
 */
const LeagueUntouchables = Html.component({
  name: "LeagueUntouchables",
  props: Schema.Struct({ competition: Schema.String, league: Schema.String, title: Schema.String }),
  model: Schema.Null,
  message: Schema.Never,
  queries: {
    // Asked as the drawer's toggle asks, in the competition's own order, so the two share one answer.
    roster: { query: GetRoster, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
    marked: { query: GetUntouchables, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
  },
  restore: false,
}).make({
  init: () => null,
  update: ($) => $.model,
  view: (h) => {
    const { competition, league, title } = h.props;
    const roster = h.queries.roster;
    const ids = AsyncResult.isSuccess(h.queries.marked) ? h.queries.marked.value.player_ids : [];
    const players = AsyncResult.isSuccess(roster) ? roster.value : [];
    const locked = players.filter((card) => ids.includes(card.player_id));
    const rest = players.filter((card) => !ids.includes(card.player_id));

    const row = (card: PlayerCard) =>
      ListRow(h, { class: "items-center py-1.5" })
        .key(card.player_id)
        .children(
          h.span.class("min-w-0 flex-1 truncate font-medium").children(nameOf(card)),
          UntouchableToggle(h, { key: card.player_id, props: { competition, league, player: card.player_id } }),
        );

    return h.div.attrs({ role: "group", "aria-label": title }).children(
      ListCard(h, {
        title,
        count: AsyncResult.isSuccess(h.queries.marked) ? `${locked.length} untouchable` : undefined,
        loading: AsyncResult.isInitial(roster),
        error: AsyncResult.isFailure(roster) ? Cause.squash(roster.cause) : null,
        children: [
          locked.length === 0 && CardNote(h).children("None."),
          ...locked.map(row),
          rest.length > 0 && Disclosure(h, { summary: [`Roster (${rest.length})`], children: rest.map(row) }),
        ],
      }),
    );
  },
});
