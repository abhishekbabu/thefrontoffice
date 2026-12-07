import { assert, describe, it } from "@effect/vitest";
import { bidFor, bidNote, bidText } from "@/components/league/managers/bids";
import { bidsOf, profileOf, profilesOf } from "@/test/managers";

const PROFILES = profilesOf([profileOf("A")], [bidsOf("WR"), bidsOf("PG", { pooled: true, bids: 2, median: 2.5 })]);

describe("what to bid on a free agent", () => {
  it("reads the bids at his first listed position", () => {
    assert.strictEqual(bidFor(PROFILES, "WR")?.position, "WR");

    assert.strictEqual(bidFor(PROFILES, "PG,SG")?.position, "PG");
  });

  it("is nothing where his position has no bids, he has none, or the league sends none", () => {
    assert.isUndefined(bidFor(PROFILES, "TE"));

    assert.isUndefined(bidFor(PROFILES, undefined));

    assert.isUndefined(bidFor(profilesOf([]), "WR"));
  });

  it("names the bid, the share it beats, and the median and top behind it", () => {
    const wr = bidsOf("WR", { suggested: 9, beats: 0.83, bids: 12, median: 7, top: 31 });

    assert.strictEqual(bidText(wr), "$9");

    assert.include(bidNote(wr), "83%");

    assert.include(bidNote(wr), "median $7, top $31");
  });

  it("says where a position had too few bids and every position's stood in", () => {
    const pg = bidFor(PROFILES, "PG")!;

    assert.include(bidNote(pg), "every position's");

    assert.include(bidNote(pg), "median $2.5");
  });
});
