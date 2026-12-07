import type { MovePlan, PlanOption, PlanStep } from "@/lib/queries/planner";

/** A period of a plan, as the app receives it: nothing made, one free move kept, the roster's 60 points. */
export function stepOf(extra: Partial<PlanStep> & Pick<PlanStep, "period">): PlanStep {
  return { label: `GW${extra.period}`, moves: [], free: 1, hits: 0, boost: "", expected: 60, rolled: true, ...extra };
}

/** A move in a plan: `add` for `drop`. */
export function moveOf(add: string, drop: string): PlanStep["moves"][number] {
  return { move_id: `${add}:${drop}`, title: `${add} for ${drop}`, add_id: add, add_name: add, drop_id: drop, drop_name: drop };
}

/** GW15–18: Wirtz for Cherki now, a free transfer kept in GW16, the Bench Boost on GW17's double, two moves in GW18. */
export const BEST: PlanOption = {
  gain: 31.6,
  steps: [
    stepOf({ period: 15, moves: [moveOf("Wirtz", "Cherki")], free: 1, expected: 58.7, rolled: false }),
    stepOf({ period: 16, free: 1, expected: 55.1 }),
    stepOf({ period: 17, free: 2, boost: "Bench Boost", expected: 71.4, rolled: false }),
    stepOf({ period: 18, moves: [moveOf("Rudoni", "Henderson"), moveOf("Saka", "Bowen")], free: 1, hits: 4, expected: 57, rolled: false }),
  ],
};

/** The plan the server answers with: the best above, making both now, and one runner-up. */
export const PLAN: MovePlan = {
  span: "GW15–18",
  best: BEST,
  now: { gain: 22.4, steps: [stepOf({ period: 15, moves: [moveOf("Wirtz", "Cherki")], rolled: false })] },
  alternatives: [{ gain: 28.1, steps: [stepOf({ period: 16, moves: [moveOf("Rudoni", "Henderson")], rolled: false })] }],
  budget: [
    { kind: "transfers", amount: 1, limit: null, hit: 4, chip: null, chips: [], label: "1 FT, next −4", tone: "neutral" },
    { kind: "chips", amount: 2, limit: null, hit: 0, chip: null, chips: ["Free Hit", "Bench Boost"], label: "Chips: Free Hit, Bench Boost", tone: "neutral" },
  ],
  allowance: { kind: "transfers", amount: 1, limit: null, hit: 4, chip: null, chips: [], label: "1 FT, next −4", tone: "neutral" },
  unit: "pts",
  funds: "£0.8m",
};
