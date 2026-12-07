/** How a move plan reads on one line apiece: its answer, each period's move and allowance, and an option in full. */
import type { MovePlan, PlanOption, PlanStep } from "@/lib/queries/planner";

/** "+31.6": a gain with its sign, to a tenth. */
export function signed(gain: number): string {
  return `${gain > 0 ? "+" : gain < 0 ? "−" : ""}${Math.abs(gain).toFixed(1)}`;
}

/** "+31.6 pts over GW15–18 vs no moves", in the plan's own unit, or that no move is worth making. */
export function headline(plan: MovePlan): string {
  if (plan.best.gain <= 0) return `No move gains over ${plan.span}`;

  return `${signed(plan.best.gain)} ${plan.unit} over ${plan.span} vs no moves`;
}

/** What a period does: its moves, "roll" where a free one is kept, or nothing. */
export function moveText(step: PlanStep): string {
  if (step.moves.length) return step.moves.map((move) => move.title).join(", ");

  return step.rolled ? "roll" : "—";
}

/** "1 of 2", "2 of 1 · −4", "2" with none made, "free" where a boost frees more than the free ones. */
export function allowanceText(step: PlanStep): string {
  if (!step.moves.length) return String(step.free);

  if (step.boost && !step.hits && step.moves.length > step.free) return "free";

  const used = `${step.moves.length} of ${step.free}`;

  return step.hits ? `${used} · −${step.hits}` : used;
}

/** An option on one line, only the periods that do something: "GW15 A for B · GW17 Bench Boost". */
export function optionLine(option: PlanOption): string {
  const busy = option.steps.filter((step) => step.moves.length || step.boost);

  if (!busy.length) return "no moves";

  return busy
    .map((step) => [step.label, step.boost, step.moves.map((move) => move.title).join(", ")].filter(Boolean).join(" "))
    .join(" · ");
}

/** "4 FT, next −4 · £3.0m · Chips: Free Hit, Bench Boost": what there is to spend, as the header says it. */
export function budgetLine(plan: MovePlan): string {
  const [allowance, ...rest] = plan.budget.map((budget) => budget.label);

  return [allowance, plan.funds, ...rest].filter(Boolean).join(" · ");
}
