/**
 * How a manager plays, as the server profiles him from the season's moves, in
 * words: his trades, his adds and whom he deals with. Read off
 * `ManagerProfiles` alone, so the needs map, the table and the drawer say a
 * manager alike in every league that sends them.
 */
import type { Answer, LeagueApi } from "@/lib/queries/cache";

export type ManagerProfiles = Answer<LeagueApi["managers"]>;

export type ManagerProfile = ManagerProfiles["profiles"][number];

/** The team's profile, by the name its rows carry; none where the league sends none or names it otherwise. */
export function profileOf(profiles: ManagerProfiles | undefined, team: string): ManagerProfile | undefined {
  return profiles?.profiles.find((p) => p.team === team);
}

/** "1 trade", "4 trades". */
export function tradesText(trades: number): string {
  return `${trades} ${trades === 1 ? "trade" : "trades"}`;
}

/** "4 trades · 2.1 adds/wk · an add every 3.5 days · most with Lizzo (2)". */
export function profileSaid(profile: ManagerProfile): string {
  const partner = profile.partners[0];

  return [
    tradesText(profile.trades),
    `${profile.adds_per_week.toFixed(1)} adds/wk`,
    profile.days_between_adds !== null && `an add every ${profile.days_between_adds.toFixed(1)} days`,
    partner && `most with ${partner.team} (${partner.trades})`,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** The drawer's owner line: "P Giddey · dealer, 4 trades". */
export function ownerSaid(owner: string, profile: ManagerProfile | undefined): string {
  return profile ? `${owner} · ${profile.style}, ${tradesText(profile.trades)}` : owner;
}
