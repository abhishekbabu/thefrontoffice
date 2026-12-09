/** A playoff race, as the API answers it, for the Season tab's tests. */
import type { PlayoffRace } from "@/components/league/season/race-lines";

type RaceTeam = PlayoffRace["teams"][number];

type Scenario = RaceTeam["scenarios"][number];

export const scenario = (over: Partial<Scenario> = {}): Scenario => ({
  target: "playoffs",
  way: "clinches",
  conditions: [{ results: [{ team_id: "t.1", team: "GM 3", wins: true, mine: true }], tiebreak: false, chance: 0.5 }],
  said: "You clinch with a win",
  chance: 0.5,
  ...over,
});

export const raceTeam = (over: Partial<RaceTeam> = {}): RaceTeam => ({
  team_id: "t.1",
  name: "GM 3",
  record: "7-5",
  mine: true,
  line: "You clinch with a win",
  live: true,
  status: "live",
  playoffs: 0.72,
  scenarios: [scenario()],
  ...over,
});

export const race = (over: Partial<PlayoffRace> = {}): PlayoffRace => ({
  week: 13,
  spots: 6,
  byes: 2,
  tiebreak: "points",
  final: false,
  with_win: 0.91,
  with_loss: 0.48,
  teams: [raceTeam()],
  ...over,
});
