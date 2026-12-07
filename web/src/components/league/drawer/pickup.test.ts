import { assert, describe, it } from "@effect/vitest";
import { moveFor, pickupVerdict } from "@/components/league/drawer/pickup";
import type { MovePlayer } from "@/lib/types";
import { actionOf } from "@/test/actions";
import { bidsOf } from "@/test/managers";
import { cardOf, role } from "@/test/players";

const moved = (side: MovePlayer["side"], player_id: string, name: string): MovePlayer => ({
  side,
  player_id,
  name,
  position: "SG",
  team: "MIA",
  held: side === "in" ? "free agent" : "bench",
  figures: [],
  as_of: null,
});

const ADD = actionOf({
  key: "add-klay",
  kind: "waiver",
  pickup: "streamer",
  reason: "4 games this week; 31.0 minutes over his last 5.",
  players: [moved("in", "klay", "Klay Thompson"), moved("out", "gobert", "Rudy Gobert")],
});

describe("the to-do list's move bringing a player in", () => {
  it("finds an add or a transfer of him, never a move taking him out or one on someone else", () => {
    assert.strictEqual(moveFor([ADD], "klay"), ADD);

    assert.isUndefined(moveFor([ADD], "gobert"));

    assert.isUndefined(moveFor([{ ...ADD, kind: "lineup" }], "klay"));

    assert.isUndefined(moveFor(null, "klay"));
  });
});

describe("the verdict on bringing a player in", () => {
  it("is the to-do list's own: what the add is for, its reason, and who goes", () => {
    const verdict = pickupVerdict(ADD, cardOf("klay", { pickup: "keeper" }));

    assert.strictEqual(verdict?.label, "Streamer");

    assert.include(verdict?.reason, ADD.reason);

    assert.include(verdict?.reason, "Drop Rudy Gobert.");
  });

  it("falls back to the wire's read where the to-do list names no move: the needs he fills and the role he borrows", () => {
    const card = cardOf("klay", { pickup: "keeper", helps: ["AST", "ST"], dependence: role("boosted") });

    const verdict = pickupVerdict(undefined, card);

    assert.strictEqual(verdict?.label, "Keeper");

    assert.include(verdict?.reason, "Helps AST, ST.");

    assert.include(verdict?.reason, "Bowers out");

    assert.notInclude(verdict?.reason, "Drop");
  });

  it("calls a transfer a transfer where the game has no streamers or keepers", () => {
    const transfer = { ...ADD, kind: "transfer" as const, pickup: null, reason: "Double gameweek, 9.2 xP." };

    assert.strictEqual(pickupVerdict(transfer, undefined)?.label, "Transfer in");
  });

  it("closes on what to bid where blind bids decide waivers", () => {
    const verdict = pickupVerdict(ADD, undefined, bidsOf("SG", { suggested: 11 }));

    assert.strictEqual(verdict?.label, "Streamer");

    assert.include(verdict?.reason, ADD.reason);

    assert.include(verdict?.reason, "$11");
  });

  it("is the bid alone where nothing else judges him", () => {
    const verdict = pickupVerdict(undefined, cardOf("klay"), bidsOf("SG", { suggested: 11 }));

    assert.include(verdict?.label, "$11");

    assert.include(verdict?.reason, "70%");
  });

  it("says nothing where neither the to-do list nor the wire judges him", () => {
    assert.isNull(pickupVerdict(undefined, cardOf("klay")));

    assert.isNull(pickupVerdict(undefined, undefined));
  });
});
