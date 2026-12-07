import type { ScheduleGrid } from "@/panels/grid/counts";

type Period = ScheduleGrid["periods"][number];

type Strength = ScheduleGrid["rows"][number]["games"][number][number]["strength"][number];

type Row = ScheduleGrid["rows"][number];

/** A period with nothing counted on it. */
export const period = (key: string, label: string, extra: Partial<Period> = {}): Period => ({
  key,
  label,
  title: "",
  mark: "",
  off: false,
  yours: null,
  theirs: null,
  open: null,
  fits: [],
  facing: "",
  against: {},
  ...extra,
});

/** A strength against `position` ("" for every one at once): rank of `scale`, toned and said. */
export const ranked = (rank: number, scale: number, position = "", tone: Strength["tone"] = "neutral", detail = ""): Strength => ({
  position,
  rank,
  scale,
  tone,
  detail,
});

/**
 * Rows from games, `[period, away, home]`, as the server lays them out: a row
 * per club, alphabetical, each game carrying its opponent's `strength`, and
 * each club's rostered players (`held`) and figures.
 */
export function rowsOf(
  periods: number,
  games: readonly (readonly [number, string, string])[],
  strength: Readonly<Record<string, readonly Strength[]>> = {},
  held: Readonly<Record<string, readonly [number, number]>> = {},
  figures: Readonly<Record<string, Readonly<Record<string, number>>>> = {},
): Row[] {
  const clubs = [...new Set(games.flatMap(([, away, home]) => [away, home]))].sort();

  return clubs.map((club) => ({
    club,
    yours: held[club]?.[0] ?? 0,
    theirs: held[club]?.[1] ?? 0,
    games: Array.from({ length: periods }, (_, i) =>
      games.flatMap(([at, away, home]) => {
        if (at !== i || (away !== club && home !== club)) return [];

        const opponent = away === club ? home : away;

        return [{ opponent, home: home === club, strength: [...(strength[opponent] ?? [])] }];
      }),
    ),
    figures: { ...(figures[club] ?? {}) },
    run: null,
  }));
}

/**
 * A daily-lineup week of five days, Thursday with no games at all: Monday four
 * teams, Tuesday two, Wednesday six, Friday two. Your lineup has two slots
 * open Tuesday (a guard's) and one Friday (a centre's); you hold two Lakers,
 * your opponent one. BOS is the softest defense, soft to guards and tough to
 * centres; PHX the toughest. The league's G slot takes PG and SG.
 */
export const WEEK: ScheduleGrid = {
  period: "day",
  periods: [
    period("2026-11-30", "Mon 30", { title: "Mon 30 Nov", yours: 9, theirs: 8, open: 0 }),
    period("2026-12-01", "Tue 1", { title: "Tue 1 Dec", yours: 8, theirs: 3, open: 2, fits: ["PG", "SG"], off: true }),
    period("2026-12-02", "Wed 2", { title: "Wed 2 Dec", yours: 10, theirs: 9, open: 0 }),
    period("2026-12-03", "Thu 3", { title: "Thu 3 Dec", yours: 0, theirs: 0, open: 0 }),
    period("2026-12-04", "Fri 4", { title: "Fri 4 Dec", yours: 9, theirs: 4, open: 1, fits: ["C"], off: true }),
  ],
  rows: rowsOf(
    5,
    [
      [0, "BOS", "LAL"],
      [0, "MIA", "NYK"],
      [1, "LAL", "DEN"],
      [2, "NYK", "BOS"],
      [2, "DEN", "MIA"],
      [2, "LAL", "PHX"],
      [4, "BOS", "DEN"],
    ],
    {
      BOS: [
        ranked(1, 30, "", "good", "softest of 30"),
        ranked(1, 30, "PG", "good", "the most to PGs"),
        ranked(2, 30, "SG", "good", "2nd-most to SGs"),
        ranked(9, 30, "SF", "neutral", "9th-most to SFs"),
        ranked(30, 30, "C", "warning", "the fewest to Cs"),
      ],
      PHX: [ranked(30, 30, "", "warning", "toughest of 30")],
    },
    { LAL: [2, 1] },
    { DEN: { Off: 2, B2B: 1 }, LAL: { Off: 1, B2B: 2 } },
  ),
  figures: [
    { label: "Off", hint: "Games in a period fewer clubs play in than usual", lower_is_better: false },
    { label: "B2B", hint: "Games the day after another", lower_is_better: true },
  ],
  positions: ["PG", "SG", "SF", "PF", "C"],
  groups: [{ label: "G", positions: ["PG", "SG"] }],
  numbered: false,
  idle: "",
  note: "",
};

/**
 * Three NFL weeks, the last two the fantasy playoffs: DET's RB matchups 3 then
 * 5 then a bye; DEN's 29 and 27; rank 1 the softest of 32 against RBs.
 */
export const WEEKS: ScheduleGrid = {
  period: "week",
  periods: [period("15", "W15"), period("16", "W16", { mark: "playoffs" }), period("17", "W17", { mark: "playoffs" })],
  rows: rowsOf(
    3,
    [
      [0, "ATL", "DET"],
      [0, "DEN", "KC"],
      [1, "DET", "CHI"],
      [1, "LAC", "DEN"],
      [2, "DEN", "LV"],
    ],
    {
      ATL: [ranked(12, 32), ranked(3, 32, "RB", "good")],
      CHI: [ranked(10, 32), ranked(5, 32, "RB", "good")],
      KC: [ranked(30, 32), ranked(29, 32, "RB", "warning")],
      LAC: [ranked(28, 32), ranked(27, 32, "RB", "warning")],
      DET: [ranked(16, 32), ranked(16, 32, "RB")],
      DEN: [ranked(16, 32), ranked(16, 32, "RB")],
      LV: [ranked(20, 32), ranked(20, 32, "RB")],
    },
  ),
  figures: [{ label: "Bye", hint: "Weeks without a game", lower_is_better: true }],
  positions: ["QB", "RB", "WR", "TE"],
  groups: [],
  numbered: true,
  idle: "bye",
  note: "",
};
