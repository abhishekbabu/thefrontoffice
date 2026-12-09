/**
 * The playoff race's words: each status as a pill, what this week is worth to
 * you, and the teams split into those with something to settle and the rest.
 */
import { percent } from "@/lib/format";
import type { Answer, LeagueApi } from "@/lib/queries/cache";
import type { Variant } from "@/lib/tone";

export type PlayoffRace = NonNullable<Answer<LeagueApi["race"]>>;

type RaceTeam = PlayoffRace["teams"][number];

/** Each status as a word on a pill, so it is never in colour alone. */
export const STATUS: Readonly<Record<RaceTeam["status"], { word: string; variant: Variant }>> = {
  clinched: { word: "In", variant: "ok" },
  eliminated: { word: "Out", variant: "muted" },
  live: { word: "Live", variant: "info" },
  open: { word: "Open", variant: "muted" },
};

/** "27% with a win · 14% with a loss": what this week is worth to you, where the season was simulated. */
export function split(race: PlayoffRace): string {
  const parts = [
    race.with_win === null || race.with_win === undefined ? null : `${percent(race.with_win)} with a win`,
    race.with_loss === null || race.with_loss === undefined ? null : `${percent(race.with_loss)} with a loss`,
  ];

  return parts.filter((part): part is string => part !== null).join(" · ");
}

/** The other teams, those with a place settled or to settle this week apart from the rest, each in table order. */
export function grouped(race: PlayoffRace) {
  const others = race.teams.filter((team) => !team.mine);

  return { listed: others.filter((team) => team.status !== "open"), open: others.filter((team) => team.status === "open") };
}

/** "Clinches a bye with a win, or … · 40%": a scenario in full, with how often the simulation settles it this week. */
export function scenarioLine(scenario: RaceTeam["scenarios"][number]): string {
  return scenario.chance === null || scenario.chance === undefined ? scenario.said : `${scenario.said} · ${percent(scenario.chance)}`;
}

/** Whether any of a team's scenarios rests on this week's results, so it has more to say than its line. */
export function hasConditions(team: RaceTeam): boolean {
  return team.scenarios.some((scenario) => scenario.conditions.some((condition) => condition.results.length > 0));
}
