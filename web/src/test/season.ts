/** A season read for luck, as the API answers it, for the Season tab's tests. */
import type { SeasonLuck, TeamLuck } from "@/components/league/season/figures";

type Injuries = NonNullable<SeasonLuck["injuries"]>;

type Absence = Injuries["absences"][number];

export const team = (over: Partial<TeamLuck> = {}): TeamLuck => ({
  team_id: "t.1",
  name: "GM 3",
  mine: true,
  record: { wins: 2, losses: 4, ties: 0 },
  all_play: { wins: 27, losses: 27, ties: 0 },
  expected_wins: 3,
  luck: -1,
  ...over,
});

export const bench = (
  week: number,
  player: string,
  lost: number,
  times = 1,
  day: string | null = null,
  armband = false,
  inferred = false,
): SeasonLuck["benched"][number] => ({
  week,
  player_id: player.toLowerCase(),
  player,
  lost,
  times,
  day,
  armband,
  inferred,
});

export const luck = (over: Partial<SeasonLuck> = {}): SeasonLuck => ({
  weeks: 6,
  through: 6,
  fortune: "unlucky",
  teams: [
    team({ team_id: "t.2", name: "Lizzo", mine: false, record: { wins: 4, losses: 2, ties: 0 }, luck: 1.6 }),
    team(),
  ],
  lineup: { unit: "starts", scored: 232, best: 255, share: 0.9098, categories: 3 },
  benched: [
    bench(5, "Buzelis", 2, 2),
    bench(3, "Ware", 1, 1, "2026-11-03"),
    bench(2, "Sengun", 1),
    bench(1, "Kuminga", 1),
  ],
  costs: [
    { week: 5, was: "loss", could: "win", categories: ["PTS", "REB"], inferred: false },
    { week: 2, was: "loss", could: "loss", categories: ["AST"], inferred: true },
  ],
  injuries: null,
  ...over,
});

export const absence = (player: string, missed: number, started: number, lost: number | null = null): Absence => ({
  player_id: player.toLowerCase(),
  player,
  missed,
  started,
  lost,
});

/** Two weeks in six a healthy roster would have turned, two players out most of it. */
export const injuries = (over: Partial<Injuries> = {}): Injuries => ({
  unit: "cats",
  weeks: 6,
  lost: 2,
  flipped: [
    { week: 2, was: "loss", could: "win", categories: ["FT%", "BLK"], inferred: false },
    { week: 4, was: "loss", could: "win", categories: ["PTS", "REB"], inferred: false },
  ],
  absences: [absence("Jaren Jackson Jr.", 17, 17), absence("Chet Holmgren", 16, 15)],
  ...over,
});
