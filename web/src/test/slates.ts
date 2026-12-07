import type { Match, Slate } from "@/lib/types";

/** One real game on a day labelled as the slate labels it, `away` at `home`. */
export const fixture = (label: string, away: string, home: string): Match => ({
  label,
  home,
  away,
  detail: "",
  tone: "neutral",
  home_score: null,
  away_score: null,
  kickoff: null,
  yours: [],
  theirs: [],
});

/** A club with nobody rostered on it and no defense read. */
const club = (name: string, extra: Partial<Slate["clubs"][number]> = {}): Slate["clubs"][number] => ({
  club: name,
  yours: 0,
  theirs: 0,
  defense: "",
  tone: "neutral",
  by_position: [],
  ...extra,
});

/**
 * A daily-lineup week of five days, Thursday with no games at all: Monday four
 * teams, Tuesday two, Wednesday six, Friday two. Your lineup has two slots
 * open Tuesday (a guard's) and one Friday (a centre's); you hold two Lakers,
 * your opponent one. BOS is the softest defense, soft to guards and tough to
 * centres; PHX the toughest. The league's G slot takes PG and SG.
 */
export const WEEK: Slate = {
  games: [
    fixture("Mon 30 Nov", "BOS", "LAL"),
    fixture("Mon 30 Nov", "MIA", "NYK"),
    fixture("Tue 1 Dec", "LAL", "DEN"),
    fixture("Wed 2 Dec", "NYK", "BOS"),
    fixture("Wed 2 Dec", "DEN", "MIA"),
    fixture("Wed 2 Dec", "LAL", "PHX"),
    fixture("Fri 4 Dec", "BOS", "DEN"),
  ],
  byes: [],
  note: "",
  lineup: [],
  positions: ["PG", "SG", "SF", "PF", "C"],
  groups: [{ label: "G", positions: ["PG", "SG"] }],
  days: [
    { label: "Mon 30 Nov", day: "2026-11-30", games: 2, yours: 9, theirs: 8, open: 0, fits: [] },
    { label: "Tue 1 Dec", day: "2026-12-01", games: 1, yours: 8, theirs: 3, open: 2, fits: ["PG", "SG"] },
    { label: "Wed 2 Dec", day: "2026-12-02", games: 3, yours: 10, theirs: 9, open: 0, fits: [] },
    { label: "Thu 3 Dec", day: "2026-12-03", games: 0, yours: 0, theirs: 0, open: 0, fits: [] },
    { label: "Fri 4 Dec", day: "2026-12-04", games: 1, yours: 9, theirs: 4, open: 1, fits: ["C"] },
  ],
  clubs: [
    club("BOS", {
      defense: "softest of 30",
      tone: "good",
      by_position: [
        { position: "PG", defense: "the most to PGs", tone: "good" },
        { position: "SG", defense: "2nd-most to SGs", tone: "good" },
        { position: "C", defense: "the fewest to Cs", tone: "warning" },
      ],
    }),
    club("DEN"),
    club("LAL", { yours: 2, theirs: 1 }),
    club("MIA"),
    club("NYK"),
    club("PHX", { defense: "toughest of 30", tone: "warning" }),
  ],
};
