import { describe, expect, it } from "vitest";
import { roleShort, roleText, soonestReturn, surname } from "@/components/league/roles/role-chip";
import { role } from "@/test/players";

describe("a role chip", () => {
  it("says a role boosted by an absence, and when the absence ends", () => {
    expect(roleText(role("boosted"))).toBe("Boosted: Bowers out, back ~12 Dec");
  });

  it("leaves the day off where no source dates a return", () => {
    const base = role("boosted");
    const undated = role("boosted", { teammates: base.teammates.map((mate) => ({ ...mate, expected_return: null })) });

    expect(roleText(undated)).toBe("Boosted: Bowers out");
  });

  it("names whom he plays behind, and whom he needs", () => {
    const [bowers] = role("behind").teammates;
    const two = role("behind", { teammates: [bowers!, { ...bowers!, name: "Draymond Green", expected_return: null }] });

    expect(roleText(two)).toBe("Behind Bowers, Green");
    expect(roleText(role("leans"))).toBe("Needs Bowers");
  });

  it("dates a shared absence by whichever of them is due back first", () => {
    const [bowers] = role("boosted").teammates;
    const later = { ...bowers!.expected_return!, day: "2026-12-20" };
    const two = role("boosted", { teammates: [{ ...bowers!, expected_return: later }, bowers!] });

    expect(soonestReturn(two)).toBe("2026-12-12");
  });

  it("reads a surname past a suffix", () => {
    expect(surname("Marvin Harrison Jr.")).toBe("Harrison");
    expect(surname("Bowers")).toBe("Bowers");
  });
});

describe("a role in a status cell", () => {
  it("dates a boost by the return that ends it, and names whom he needs or sits behind", () => {
    expect(roleShort(role("boosted"))).toContain("12 Dec");
    expect(roleShort(role("leans"))).toContain("Bowers");
    expect(roleShort(role("behind"))).toContain("Bowers");
  });

  it("names the first of several teammates and counts the rest, so the chip stays short", () => {
    const [bowers] = role("behind").teammates;
    const three = role("behind", { teammates: [bowers!, { ...bowers!, name: "Draymond Green" }, { ...bowers!, name: "Jalen Green" }] });

    expect(roleShort(three)).toBe("behind Bowers +2");
  });
});
