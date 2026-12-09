import { Schema } from "effect"
import { Tone } from "./Values"

export const BudgetKind = Schema.Literals(["adds", "faab", "priority", "transfers", "chips"])

export type BudgetKind = typeof BudgetKind.Type

/** One thing a league rations moves by, as it stands for the manager this period. */
export const MoveBudget = Schema.Struct({
  kind: BudgetKind,
  amount: Schema.Int.annotate({
    description:
      "Adds left this period; FAAB dollars left; free transfers banked; for priority, the manager's place in the waiver order, 1 claiming first.",
  }),
  limit: Schema.NullOr(Schema.Int).annotate({
    description: "Adds a period allows, where the kind has a cap; None where the league names none.",
  }),
  hit: Schema.Int.annotate({
    description: "Points each move past `amount` costs, as FPL charges 4; 0 where a move past it is refused instead.",
  }),
  chip: Schema.NullOr(Schema.String).annotate({
    description:
      "For transfers: the chip played on this period that makes its moves free and unlimited, as FPL's Wildcard or Free Hit; `amount` is then what is banked for after it, and `hit` is 0.",
  }),
  chips: Schema.Array(Schema.String).annotate({ description: "For chips: each one still to play, by name." }),
  label: Schema.String.annotate({
    description:
      "'2 of 3 adds left', '$37 FAAB', 'Waiver #4', '1 FT, next −4', 'Wildcard: unlimited FT',\n'Chips: Free Hit, Bench Boost': the budget as a page and a terminal say it.",
  }),
  tone: Tone.annotate({
    description:
      "'warning' once a rationed move is spent — no adds, no budget, the next transfer a hit; 'good' while a\nchip makes every transfer free; else neutral.",
  }),
}).annotate({
  identifier: "MoveBudget",
  description:
    "One thing a league rations moves by, as it stands for the manager this period.\n\nA league can ration by more than one at once — a weekly add limit beside a\nwaiver budget, a waiver order beside either — so a competition answers with\neach it has, never a blend of them.",
})

export type MoveBudget = typeof MoveBudget.Type
