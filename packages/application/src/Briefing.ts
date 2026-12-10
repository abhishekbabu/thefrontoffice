import type { CompetitionContext, ScoutReport } from "@fo/domain"

/**
 * What a follow-up conversation is seeded with, instead of the prompt that
 * produced its answer (`application/briefing.py`). The history is resent on
 * every turn, and a generation prompt is dominated by the players considered
 * and passed over: a conversation starts from the situation, the constraints
 * and the roster, plus only what it is about, saying what was left out.
 */

export const LEFT_OUT =
  "NOTE: the full candidate pool is not included here. If asked about a player not shown above, say you " +
  "would need to re-run the report rather than estimating their numbers."

/** The parts that say something, as one text: blank ones dropped, each a paragraph. */
export const sections = (...parts: ReadonlyArray<string>): string =>
  parts
    .map((part) => part.trim())
    .filter((part) => part !== "")
    .join("\n\n")

/** `body` under its heading; nothing at all where it is empty, rather than a heading over nothing. */
export const titled = (title: string, body: string): string => (body.trim() !== "" ? `${title}:\n${body}` : "")

/** The manager's roster, as the prompt carried it. */
export const roster = (context: CompetitionContext): string =>
  context.rosterLines
    .map(([, line]) => line)
    .join("")
    .trim()

/** The prompt's lines on the candidates named in `names`, in the prompt's order. */
export const candidates = (context: CompetitionContext, names: ReadonlySet<string>): string =>
  context.candidateLines
    .filter(([name]) => names.has(name))
    .map(([, line]) => line)
    .join("")
    .trim()

/**
 * A compact context for follow-up questions about `report`: the situation,
 * constraints and roster, plus only the candidates the report named, saying
 * so, so the model declines rather than inventing numbers for one it cannot see.
 */
export const ofReport = (context: CompetitionContext, report: ScoutReport): string => {
  const named = new Set([...report.moves.map((m) => m.player), ...report.moves.flatMap((m) => (m.replaces !== "" ? [m.replaces] : []))])
  const kept = candidates(context, named)
  return sections(
    "This is a condensed briefing on a report you just produced.",
    context.situation,
    context.constraints,
    context.extra,
    titled("CURRENT ROSTER", roster(context)),
    "PLAYERS NAMED IN THE REPORT:\n" + (kept || "(none)"),
    LEFT_OUT,
  )
}
