import {
  type Action,
  AnalysisModel,
  type CompetitionContext,
  type Failure,
  type Judgment,
  type Move,
  type MoveAction,
  type Provider,
  type ScoutReport,
  Stores,
  type TaskVerdict,
  taskId,
} from "@fo/domain"
import { DateTime, Duration, Effect, Option } from "effect"
import { digest, isCurrent } from "./Answers"
import { ScoutAnswer, type MoveAnswer, type VerdictAnswer } from "./Formats"
import * as Forecasting from "./Forecasting"
import { wire } from "./Logs"
import * as Marks from "./Marks"

/**
 * The scouting pipeline, the same for every competition
 * (`application/scouting.py`): the provider's context, priced by the week's
 * forecast where there is one, judged by the model and kept, with every
 * figure and item the provider's. The model judges the items; it is never
 * given a field to restate a figure in, so a hallucinated rank cannot reach the page.
 */

/** How old a judgment of a week that has since changed may grow before it is asked again unprompted. */
export const REJUDGE_AFTER = Duration.hours(12)

/** Each action's verb, and how it joins the player it `replaces`: `MOVE_WORDS`. */
const MOVE_WORDS: Readonly<Record<MoveAction, readonly [string, string]>> = {
  ADD: ["Add", ", drop"],
  DROP: ["Drop", ""],
  START: ["Start", " over"],
  BENCH: ["Bench", " for"],
  TRANSFER: ["Bring in", " for"],
  CAPTAIN: ["Captain", ""],
  MONITOR: ["Watch", ""],
}

/** A move the model wrote, as the domain keeps it, worded as an instruction: `Move.title`. */
export const move = (answer: MoveAnswer): Move => {
  const [verb, join] = MOVE_WORDS[answer.action]
  const rest = answer.replaces !== "" && join !== "" ? `${join} ${answer.replaces}` : ""
  return { ...answer, title: `${verb} ${answer.player}${rest}` }
}

/** A player's name as the model wrote it, without the "(WR, ATL)" it tends to add, for matching. */
const nameOf = (written: string): string => (written.split(" (")[0] ?? "").trim().toLowerCase()

/** The moves that let no untouchable player go: the manager's call, which the model is told and may ignore. */
export const kept = (moves: ReadonlyArray<Move>, untouchable: ReadonlySet<string>): Array<Move> => {
  const names = new Set([...untouchable].map(nameOf))
  if (names.size === 0) return [...moves]
  const letsGo = (m: Move) =>
    m.action === "DROP" ? names.has(nameOf(m.player)) : (m.action === "ADD" || m.action === "TRANSFER") && m.replaces !== "" && names.has(nameOf(m.replaces))
  return moves.filter((m) => !letsGo(m))
}

/** The moves about a player no to-do item already turns on: the list's own pickups, suggested again, read as two things to do. */
export const unlisted = (moves: ReadonlyArray<Move>, listed: ReadonlySet<string>): Array<Move> => {
  const names = new Set([...listed].map(nameOf))
  return moves.filter((m) => !names.has(nameOf(m.player)))
}

/** The model's moves, less any add worth less a game over the season than the player it drops; unknown worth keeps it. */
export const worthMaking = (moves: ReadonlyArray<Move>, worth: Readonly<Record<string, number>>) =>
  Effect.gen(function* () {
    const byName = new Map(Object.entries(worth).map(([name, value]) => [nameOf(name), value] as const))
    const found: Array<Move> = []
    for (const m of moves) {
      const added = byName.get(nameOf(m.player))
      const dropped = byName.get(nameOf(m.replaces))
      if (m.action === "ADD" && added !== undefined && dropped !== undefined && dropped > added) {
        yield* Effect.logInfo(`Dropping a suggested add of ${m.player} for ${m.replaces}, who is worth more a game`)
        continue
      }
      found.push(m)
    }
    return found
  })

/** The moves every player named in can still be moved, where the competition says who can. */
const stillOpen = (moves: ReadonlyArray<Move>, movable: ReadonlySet<string> | undefined): Array<Move> => {
  if (movable === undefined) return [...moves]
  const names = new Set([...movable].map(nameOf))
  return moves.filter((m) => names.has(nameOf(m.player)) && (m.replaces === "" || names.has(nameOf(m.replaces))))
}

/** A kept judgment's moves that still stand against the week as it is now, as the week's page shows them. */
export const standingMoves = (moves: ReadonlyArray<Move>, context: CompetitionContext) =>
  Effect.map(worthMaking(unlisted(stillOpen(moves, context.movable), context.listed), context.worth), (found) => kept(found, context.untouchable))

/**
 * `context` with its to-do items as `tasks`, each with what it does to the
 * chance of winning, and the prompt told those odds by item id, so the model
 * can disagree with a move the simulation prices at a loss.
 */
export const pricedContext = (context: CompetitionContext, tasks: ReadonlyArray<Action>): CompetitionContext => {
  const lines = tasks.flatMap((task, i) =>
    task.win_change !== null
      ? [`- ${taskId(i + 1)} ${task.title}: ${Forecasting.signedPercent(task.win_change)} to win` + (Forecasting.losing(task) ? " (a loss)" : "")]
      : [],
  )
  if (lines.length === 0) return { ...context, tasks }
  const odds =
    "\n\nWIN ODDS — the engine's simulation of this week, for each TO DO item it played. These are the engine's " +
    "figures and stand whatever the reason says: never AGREE to an item priced at a loss.\n" +
    lines.join("\n")
  return { ...context, tasks, prompt: context.prompt + odds }
}

/** The model's verdicts by item id, only those naming a listed item once: one on nothing, or a second, could not be shown honestly. */
const verdicts = (found: ReadonlyArray<VerdictAnswer>, count: number) =>
  Effect.gen(function* () {
    const known = new Set(Array.from({ length: count }, (_, i) => taskId(i + 1)))
    const byTask = new Map<string, TaskVerdict>()
    for (const verdict of found) {
      if (known.has(verdict.task) && !byTask.has(verdict.task)) byTask.set(verdict.task, verdict)
      else yield* Effect.logWarning(`Dropping a verdict on unknown or repeated task ${verdict.task}`)
    }
    if (byTask.size < count) yield* Effect.logInfo(`The model judged ${byTask.size} of ${count} to-do items`)
    return byTask
  })

/**
 * Whether the week has moved on far enough to judge it again unasked: an item
 * the judgment never saw, or one it judged that is gone, at once; an item
 * reworded only once the judgment is over `REJUDGE_AFTER` old.
 */
export const due = (judged: Stores.Judged, context: CompetitionContext, now: DateTime.Utc): boolean => {
  const current = new Set(context.tasks.flatMap((t) => (t.key !== "" ? [t.key] : [])))
  const then = new Set(judged.answer.tasks.flatMap((t) => (t.key !== "" ? [t.key] : [])))
  if (current.size !== then.size || [...current].some((k) => !then.has(k))) return true
  if (current.size === 0) return false
  const age = DateTime.distance(DateTime.makeUnsafe(judged.answered_at), now)
  return !isCurrent(judged, context.prompt) && Duration.isGreaterThan(age, REJUDGE_AFTER)
}

/** Whether the list judged is another version of the list now: an item added, gone or reworded since. */
export const movedOn = (judged: Stores.Judged, context: CompetitionContext): boolean => {
  const now = new Set(context.tasks.map((t) => t.fingerprint))
  const then = new Set(judged.answer.tasks.map((t) => t.fingerprint))
  return now.size !== then.size || [...now].some((f) => !then.has(f))
}

/** The scouting engine over one competition's provider, its judgments kept under `key`. */
export const make = (key: string, provider: Provider, stores: Stores.Stores) => {
  const scope = (leagueId: string) => Marks.scoutScope(key, leagueId)

  /** The provider's context, each item priced by the week's forecast where there is one; unpriced where it fails. */
  const context = (leagueId: string): Effect.Effect<CompetitionContext, Failure> =>
    Effect.gen(function* () {
      const build = provider.core.buildContext
      if (build === undefined) return yield* Effect.die("No prompt for this competition here")
      const found = yield* build(leagueId)
      if (Option.isNone(provider.ports.ForecastProvider)) return found
      const matchup = yield* provider.ports.ForecastProvider.value.matchupInput(leagueId).pipe(
        Effect.catch((error) => Effect.as(Effect.logWarning(`Judging the to-do list unpriced, the forecast failed: ${error.detail}`), Option.none())),
      )
      if (Option.isNone(matchup)) return found
      return pricedContext(found, Forecasting.priced(found.tasks, Forecasting.forecastOf(matchup.value), matchup.value))
    })

  /** The model's report on `found`: its judgement, with the provider's own figures and items, each with its verdict. */
  const ask = (found: CompetitionContext) =>
    Effect.gen(function* () {
      const ai = yield* AnalysisModel
      const answer = yield* ai.generateStructured(found.prompt, ScoutAnswer)
      const byTask = yield* verdicts(answer.verdicts, found.tasks.length)
      const tasks = found.tasks.map((task, i) => ({ ...task, verdict: Marks.overruled(task, byTask.get(taskId(i + 1)) ?? null) }))
      const moves = kept(yield* worthMaking(unlisted(answer.moves.map(move), found.listed), found.worth), found.untouchable)
      return { situation: answer.situation, focus: answer.focus, moves, strategy: answer.strategy, tasks, headline: found.headline } satisfies ScoutReport
    })

  /** The judged report: the kept one where nothing it read has changed, else the model's, kept. */
  const report = (leagueId: string) =>
    Effect.gen(function* () {
      const found = yield* context(leagueId)
      const judged = yield* stores.judgments.latest(scope(leagueId))
      if (Option.isSome(judged) && isCurrent(judged.value, found.prompt)) return judged.value.answer
      const answer = yield* ask(found)
      const remembered = { answer, inputs: digest(found.prompt), answered_at: wire(yield* DateTime.now) }
      yield* stores.judgments.save(scope(leagueId), remembered)
      return answer
    })

  /**
   * The league's last judgment, without asking anything new, its moves read
   * back through the week as it stands now; unchecked where the week will not load.
   */
  const latest = (leagueId: string): Effect.Effect<Judgment | null> =>
    Effect.gen(function* () {
      const judged = yield* stores.judgments.latest(scope(leagueId))
      if (Option.isNone(judged)) return null
      const unchecked: Judgment = { ...judged.value, due: false, stale: false }
      const found = yield* context(leagueId).pipe(Effect.option)
      if (Option.isNone(found)) {
        yield* Effect.logWarning(`${key}: showing the kept judgment unchecked, the week would not load`)
        return unchecked
      }
      const moves = yield* standingMoves(judged.value.answer.moves, found.value)
      return {
        ...unchecked,
        answer: { ...judged.value.answer, moves },
        due: due(judged.value, found.value, yield* DateTime.now),
        stale: movedOn(judged.value, found.value),
      }
    })

  return { context, report, latest }
}
