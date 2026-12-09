import { describe, expect, it } from "vitest";
import { grouped, hasConditions, scenarioLine, split, STATUS } from "@/components/league/season/race-lines";
import { race, raceTeam, scenario } from "@/test/race";

describe("the race's words", () => {
  it("says what this week is worth to you only where the season was simulated", () => {
    expect(split(race())).toBe("91% with a win · 48% with a loss");
    expect(split(race({ with_win: null, with_loss: null }))).toBe("");
  });

  it("sets your team apart, and the teams with nothing to settle apart from the rest, in table order", () => {
    const teams = [
      raceTeam({ team_id: "a", mine: false, status: "clinched" }),
      raceTeam({ team_id: "b", mine: false, status: "open" }),
      raceTeam(),
      raceTeam({ team_id: "c", mine: false, status: "live" }),
    ];

    const { listed, open } = grouped(race({ teams }));

    expect(listed.map((team) => team.team_id)).toEqual(["a", "c"]);
    expect(open.map((team) => team.team_id)).toEqual(["b"]);
  });

  it("gives a scenario its chance where one was simulated", () => {
    expect(scenarioLine(scenario({ said: "Out with a loss", chance: 0.25 }))).toBe("Out with a loss · 25%");
    expect(scenarioLine(scenario({ said: "Out with a loss", chance: null }))).toBe("Out with a loss");
  });

  it("has more to say than its line only where a scenario rests on this week's results", () => {
    const settled = scenario({ conditions: [{ results: [], tiebreak: false, chance: null }] });

    expect(hasConditions(raceTeam())).toBe(true);
    expect(hasConditions(raceTeam({ scenarios: [settled] }))).toBe(false);
  });

  it("says every status in a word", () => {
    expect(Object.values(STATUS).every((status) => status.word.length > 0)).toBe(true);
  });
});
