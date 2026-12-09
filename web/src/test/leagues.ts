import type { Competition, League } from "@/lib/types";

/** A competition as the app receives it, offering nothing a test does not switch on. */
export function competitionOf(extra: Partial<Competition> & Pick<Competition, "key">): Competition {
  return {
    sport: "",
    competition: "",
    platform: "",
    label: "",
    name: "",
    week_word: "week",
    judges_wire: false,
    plans_weeks: false,
    plans_moves: false,
    browses_weeks: false,
    browses_days: false,
    draws_grid: false,
    finds_trades: false,
    evaluates_offers: false,
    counters_offers: false,
    shops_players: false,
    logs_trades: false,
    reads_luck: false,
    reads_race: false,
    reads_needs: false,
    profiles_managers: false,
    searches_players: false,
    reads_trends: false,
    refreshes: false,
    dates_reads: false,
    forecasts: false,
    grades_calls: false,
    syncs: false,
    one_squad: false,
    configured: true,
    requires: "",
    blocked: null,
    ...extra,
  };
}

/** A league as the app receives it. */
export function leagueOf(league_id: string): League {
  return { league_id, name: "", detail: "", url: "", public: false };
}
