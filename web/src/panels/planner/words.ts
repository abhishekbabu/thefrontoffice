/** A plan's moves in the league's own word, read off its allowance: transfers, or adds. */
import type { MovePlan } from "@/lib/queries/planner";

/** Whether the plan's moves are adds, rationed by a weekly limit, rather than transfers. */
export function adds(plan: MovePlan): boolean {
  return plan.budget.some((budget) => budget.kind === "adds");
}

/** "Transfer now" or "Add now": every move made in the first period, in the league's word for a move. */
export function nowLabel(plan: MovePlan): string {
  return adds(plan) ? "Add now" : "Transfer now";
}
