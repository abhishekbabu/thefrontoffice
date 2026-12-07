import { describe, expect, it } from "vitest";
import { hangingOn, returnCalendar } from "@/components/league/roles/return-calendar";
import type { PlayerCard } from "@/lib/types";
import { role } from "@/test/players";

const card = (id: string, name: string, extra: Partial<PlayerCard> = {}): PlayerCard => ({
  player_id: id,
  club: "",
  helps: [],
  range: null,
  standing: {},
  this_week: null,
  columns: { Player: name },
  values: {},
  pickup: null,
  claim: null,
  ruled_out: false,
  lineup: null,
  folded: [],
  folded_over: "",
  expected_return: null,
  dependence: null,
  dependences: [],
  market: null,
  as_of: null,
  notes: {},
  tones: {},
  roles: { Player: "player" },
  ...extra,
});

const back = (day: string | null, firm = true): PlayerCard["expected_return"] => ({
  day,
  firm,
  source: "ESPN",
  status: "Out",
  word: "",
  as_of: "2026-12-01",
  url: "",
});

describe("the return calendar", () => {
  it("dates your hurt players soonest first, and those no source dates last", () => {
    const days = returnCalendar([
      card("a", "Jaylen Brown", { expected_return: back("2026-12-20") }),
      card("b", "Tyrese Haliburton", { expected_return: back(null, false) }),
      card("c", "Kawhi Leonard", { expected_return: back("2026-12-08", false) }),
      card("d", "Healthy Guy"),
    ]);

    expect(days.map((d) => [d.day, d.returns.map((r) => [r.name, r.firm])])).toEqual([
      ["2026-12-08", [["Kawhi Leonard", false]]],
      ["2026-12-20", [["Jaylen Brown", true]]],
      [null, [["Tyrese Haliburton", false]]],
    ]);
  });

  it("lists every teammate out whom a role hangs on under the player it moves, soonest back first", () => {
    const fears = role("boosted", {
      teammates: [{ ...role("boosted").teammates[0]!, name: "Jeremiah Fears", player_id: "f", expected_return: null }],
    });

    const groups = hangingOn([
      card("m", "Michael Mayer", { dependence: fears, dependences: [fears, role("boosted")] }),
      card("j", "Jakobi Meyers", { dependences: [role("leans", { back: false })] }),
      card("k", "Kept Playing", { dependences: [role("behind")] }),
    ]);

    expect(groups).toEqual([
      {
        player: { id: "m", name: "Michael Mayer" },
        mates: [
          { name: "Brock Bowers", day: "2026-12-12", firm: true, effect: "loses" },
          { name: "Jeremiah Fears", day: null, firm: false, effect: "loses" },
        ],
      },
      {
        player: { id: "j", name: "Jakobi Meyers" },
        mates: [{ name: "Brock Bowers", day: "2026-12-12", firm: true, effect: "gains" }],
      },
    ]);

    expect(returnCalendar([card("m", "Michael Mayer", { dependences: [role("boosted")] })])).toEqual([]);
  });

  it("files a teammate who is also yours once, on your own row, with whom his return moves", () => {
    const players = [
      card("te1", "Brock Bowers", { expected_return: back("2026-12-12") }),
      card("m", "Michael Mayer", { dependences: [role("boosted")] }),
      card("j", "Jakobi Meyers", { dependences: [role("leans", { back: false })] }),
    ];

    expect(returnCalendar(players).flatMap((d) => d.returns)).toEqual([
      {
        name: "Brock Bowers",
        open: "te1",
        firm: true,
        loses: [{ id: "m", name: "Michael Mayer" }],
        gains: [{ id: "j", name: "Jakobi Meyers" }],
      },
    ]);

    expect(hangingOn(players)).toEqual([]);
  });
});
