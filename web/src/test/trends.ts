/** Usage trends as the server answers them, built a field at a time. */
import type { components } from "@/lib/schema";

type UsageTrend = components["schemas"]["UsageTrend"];

type Opportunity = components["schemas"]["Opportunity"];

/** One share: `way` as given, its run the season figure then the recent one. */
export function share(label: string, season: number, recent: number, way: Opportunity["way"], percent = false): Opportunity {
  return { label, season, recent, way, percent, run: [season, season, recent, recent] };
}

/** A player's trend: rising on minutes and usage unless `extra` says otherwise. */
export function trendOf(player_id: string, extra: Partial<UsageTrend> = {}): UsageTrend {
  return {
    player_id,
    name: player_id,
    position: "C",
    team: "MIA",
    status: "",
    held: "free",
    games: 5,
    measures: [share("Min", 21, 31, "up"), share("Usg", 15, 19, "up")],
    rising: true,
    breakout: true,
    lift: 0.4,
    reason: null,
    new_starter: false,
    start_source: "reported",
    ...extra,
  };
}
