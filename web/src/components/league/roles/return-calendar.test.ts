import { describe, expect, it } from "vitest";
import { returnCalendar } from "@/components/league/roles/return-calendar";
import type { PlayerCard } from "@/lib/types";
import { role } from "@/test/players";

const card = (id: string, name: string, extra: Partial<PlayerCard> = {}): PlayerCard => ({
  player_id: id,
  columns: { Player: name },
  values: {},
  ruled_out: false,
  expected_return: null,
  dependence: null,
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

  it("puts a teammate yours hang on on his day, with who loses work and who gains when he is back", () => {
    const days = returnCalendar([
      card("m", "Michael Mayer", { dependence: role("boosted") }),
      card("j", "Jakobi Meyers", { dependence: role("leans", { back: false }) }),
    ]);

    expect(days).toEqual([
      {
        day: "2026-12-12",
        returns: [
          {
            name: "Brock Bowers",
            open: "m",
            firm: true,
            loses: [{ id: "m", name: "Michael Mayer" }],
            gains: [{ id: "j", name: "Jakobi Meyers" }],
          },
        ],
      },
    ]);
  });

  it("leaves off a teammate who already plays, and a roster with nobody out has no calendar", () => {
    expect(returnCalendar([card("m", "Michael Mayer", { dependence: role("behind") })])).toEqual([]);
  });

  it("files a teammate who is also yours once, on your own row", () => {
    const days = returnCalendar([
      card("te1", "Brock Bowers", { expected_return: back("2026-12-12") }),
      card("m", "Michael Mayer", { dependence: role("boosted") }),
    ]);

    expect(days.flatMap((d) => d.returns)).toEqual([
      { name: "Brock Bowers", open: "te1", firm: true, loses: [{ id: "m", name: "Michael Mayer" }], gains: [] },
    ]);
  });
});
