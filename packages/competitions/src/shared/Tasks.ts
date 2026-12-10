import { type Action, actionLines, taskId } from "@fo/domain"

/** The week's to-do list as a model reads it (`competitions/tasks.py`): numbered, so a verdict can name the item it judges. */

/** One to-do item as the model reads it: its id, the move, why, who it moves and where each stands, and what it rests on. */
export const taskLine = (position: number, task: Action): string => {
  const when = task.when !== "" ? ` (${task.when})` : ""
  const evidence = actionLines(task).map((line) => `    ${line}\n`).join("")
  return `- ${taskId(position)} [${task.urgency}, ${task.kind}] ${task.title}${when}. ${task.reason}\n${evidence}`
}

/** Every item, numbered from 1 in the order given (`taskId`); empty for none. */
export const taskLines = (tasks: ReadonlyArray<Action>): string => tasks.map((task, i) => taskLine(i + 1, task)).join("")
