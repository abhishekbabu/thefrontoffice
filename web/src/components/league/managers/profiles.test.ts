import { assert, describe, it } from "@effect/vitest";
import { ownerSaid, profileOf, profileSaid, tradesText } from "@/components/league/managers/profiles";
import { styleRule } from "@/components/league/managers/style";
import { profileOf as fakeProfile, profilesOf } from "@/test/managers";

const GIDDEY = fakeProfile("P Giddey", {
  style: "dealer",
  trades: 4,
  adds: 27,
  adds_per_week: 2.08,
  days_between_adds: 3.46,
  partners: [{ team: "Lizzo", trades: 2 }, { team: "Flaggots", trades: 1 }],
});

describe("a manager's profile in words", () => {
  it("is found by the name the league's rows carry, and is nothing for a free agent", () => {
    const profiles = profilesOf([GIDDEY]);

    assert.strictEqual(profileOf(profiles, { id: "", name: "P Giddey" }), GIDDEY);

    assert.isUndefined(profileOf(profiles, { id: "", name: "Free agent" }));

    assert.isUndefined(profileOf(undefined, { id: "", name: "P Giddey" }));
  });

  it("is found by the team's id first, so a team renamed since still finds its own", () => {
    const keyed = fakeProfile("Old Name", { team_id: "t.4" });

    const profiles = profilesOf([fakeProfile("New Name"), keyed]);

    assert.strictEqual(profileOf(profiles, { id: "t.4", name: "New Name" }), keyed);
  });

  it("names his trades, adds a week, the time between them and his usual partner", () => {
    const said = profileSaid(GIDDEY);

    ["4 trades", "2.1 adds/wk", "3.5 days", "Lizzo (2)"].forEach((fact) => assert.include(said, fact));

    assert.notInclude(profileSaid(fakeProfile("Quiet", { trades: 1 })), "days");
  });

  it("closes the drawer's owner line with his style and trades, and leaves an unprofiled owner bare", () => {
    const said = ownerSaid("P Giddey", GIDDEY);

    ["P Giddey", "dealer", "4 trades"].forEach((fact) => assert.include(said, fact));

    assert.strictEqual(ownerSaid("Free agent", undefined), "Free agent");

    assert.strictEqual(tradesText(1), "1 trade");
  });

  it("says each style's rule by the league's own thresholds", () => {
    const profiles = profilesOf([GIDDEY]);

    assert.include(styleRule("dealer", profiles), "3+ trades");

    assert.include(styleRule("streamer", profiles), "over 1.5 adds/wk");

    assert.include(styleRule("holder", profiles), "1.5 adds/wk or fewer");
  });
});
