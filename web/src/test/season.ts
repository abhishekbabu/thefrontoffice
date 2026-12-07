/** A season read for luck, as the API answers it, for the Season tab's tests. */
import type { SeasonLuck, TeamLuck } from "@/components/league/season/figures";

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

export const bench = (week: number, player: string, lost: number, times = 1, day: string | null = null) => ({
  week,
  player_id: player.toLowerCase(),
  player,
  lost,
  times,
  day,
});

export const luck = (over: Partial<SeasonLuck> = {}): SeasonLuck => ({
  weeks: 6,
  through: 6,
  fortune: "unlucky",
  teams: [
    team({ team_id: "t.2", name: "Lizzo", mine: false, record: { wins: 4, losses: 2, ties: 0 }, luck: 1.6 }),
    team(),
  ],
  lineup: { unit: "starts", scored: 232, best: 255, share: 0.9098 },
  benched: [
    bench(5, "Buzelis", 2, 2),
    bench(3, "Ware", 1, 1, "2026-11-03"),
    bench(2, "Sengun", 1),
    bench(1, "Kuminga", 1),
  ],
  ...over,
});
