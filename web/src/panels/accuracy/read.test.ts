import { describe, expect, it } from "vitest";
import { gradeLine, range, verdict, type Calibration } from "./read";

const bucket = (low: number, predicted: number, won: number, drift: "right" | "low" | "high", matchups = 10) => ({
  low,
  high: low + 0.1,
  matchups,
  predicted,
  won,
  drift,
});

const calibration = (drift: Calibration["drift"], buckets: Calibration["buckets"]): Calibration => ({
  matchups: buckets.reduce((sum, b) => sum + b.matchups, 0),
  brier: 0.2,
  buckets,
  drift,
});

describe("verdict", () => {
  it("leads with the overall read, then names the bucket furthest off", () => {
    const weeks = calibration("right", [
      bucket(0.2, 0.25, 0.4, "low"),
      bucket(0.7, 0.75, 0.6, "high"),
      bucket(0.5, 0.55, 0.85, "low"),
    ]);

    expect(verdict(weeks)).toBe("Win chances are well calibrated; 50–60% calls win more than said");
  });

  it("says which way chances run where they are off overall, without a bucket", () => {
    expect(verdict(calibration("high", [bucket(0.7, 0.75, 0.4, "high")]))).toBe(
      "Win chances are too high: you win less than said",
    );
  });

  it("has nothing to say before any week is settled", () => {
    expect(verdict(calibration(null, []))).toBeNull();
  });
});

describe("range", () => {
  it("writes a bucket as whole percentages", () => {
    expect(range({ low: 0.2, high: 0.30000000000000004 })).toBe("20–30%");
  });
});

describe("gradeLine", () => {
  it("counts a kind of call made and how many of those settled went right", () => {
    expect(gradeLine({ kind: "streamer", made: 12, graded: 10, hits: 7 })).toBe("Streamers 12 · paid off 7 of 10");
    expect(gradeLine({ kind: "trade", made: 2, graded: 0, hits: 0 })).toBe("Trades 2 · none settled yet");
    expect(gradeLine({ kind: "market", made: 5, graded: 3, hits: 2 })).toBe("Market calls 5 · went as called 2 of 3");
  });
});
