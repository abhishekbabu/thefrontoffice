/** A league's manager profiles and winning bids, as the server sends them, for tests. */
import type { ManagerProfile, ManagerProfiles } from "@/components/league/managers/profiles";
import type { PositionBids } from "@/components/league/managers/bids";

export function profileOf(team: string, overrides: Partial<ManagerProfile> = {}): ManagerProfile {
  return {
    team,
    team_id: "",
    is_mine: false,
    trades: 0,
    adds: 0,
    adds_per_week: 0,
    days_between_adds: null,
    style: "holder",
    partners: [],
    ...overrides,
  };
}

export function bidsOf(position: string, overrides: Partial<PositionBids> = {}): PositionBids {
  return { position, bids: 12, median: 7, top: 31, suggested: 9, beats: 0.7, pooled: false, ...overrides };
}

export function profilesOf(profiles: ManagerProfile[], bids: PositionBids[] = []): ManagerProfiles {
  return { profiles, weeks: 13, dealer_trades: 3, streamer_adds: 1.5, beat_share: 0.7, bids };
}
