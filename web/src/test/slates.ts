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

/**
 * A daily-lineup week of four days with games, Thursday idle: Monday four
 * teams, Tuesday two, Wednesday six, Friday two. Your lineup has two slots
 * open Tuesday (a guard's) and one Friday (a centre's); you hold two Lakers, your opponent one. BOS is
 * the softest defense, PHX the toughest.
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
  days: [
    { label: "Mon 30 Nov", day: "2026-11-30", yours: 9, theirs: 8, open: 0, fits: [] },
    { label: "Tue 1 Dec", day: "2026-12-01", yours: 8, theirs: 3, open: 2, fits: ["PG", "SG"] },
    { label: "Wed 2 Dec", day: "2026-12-02", yours: 10, theirs: 9, open: 0, fits: [] },
    { label: "Fri 4 Dec", day: "2026-12-04", yours: 9, theirs: 4, open: 1, fits: ["C"] },
  ],
  clubs: [
    { club: "BOS", yours: 0, theirs: 0, defense: "softest of 30", tone: "good" },
    { club: "DEN", yours: 0, theirs: 0, defense: "", tone: "neutral" },
    { club: "LAL", yours: 2, theirs: 1, defense: "", tone: "neutral" },
    { club: "MIA", yours: 0, theirs: 0, defense: "", tone: "neutral" },
    { club: "NYK", yours: 0, theirs: 0, defense: "", tone: "neutral" },
    { club: "PHX", yours: 0, theirs: 0, defense: "toughest of 30", tone: "warning" },
  ],
};
