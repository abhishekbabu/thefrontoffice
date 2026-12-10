import {
  type Action,
  type AiFailure,
  AnalysisModel,
  actionLines,
  type CompetitionContext,
  type Failure,
  type HistoryTurn,
  type LeagueSchedule,
  Order,
  type PlayerCard,
  type PlayerDetail,
  type Provider,
  type Stores,
  type Subject,
  SubjectGoneError,
} from "@fo/domain"
import { Effect, Option, Ref, Semaphore } from "effect"
import * as Briefing from "./Briefing"
import * as Marks from "./Marks"
import { standingMoves } from "./Scouting"

/**
 * Questions asked of what is on screen (`application/asking.py`). A question
 * about one to-do item, one player or one page needs that thing, the roster
 * around it and the week's situation, so that is what the conversation is
 * briefed with: on each the first time it is on screen, rather than on
 * everything at once, so its history holds only what was looked at.
 */

export const ROLE =
  "You are this fantasy manager's assistant, open beside their league in The Front Office. " +
  "Each message says what is on their screen. The facts of each page, player and to-do item arrive " +
  "the first time it is on screen, as of that moment. Answer briefly and concretely from those " +
  "facts — role, usage, trend, news and matchup ahead of any projection — and say so when a " +
  "question needs something not shown."

/** Free agents a briefing lists: the top of the pool as the page opens on it. */
export const FREE_AGENTS_SHOWN = 25

/** League moves a briefing lists, most recent first. */
export const ACTIVITY_SHOWN = 15

export const PAGE_NAMES: Readonly<Record<string, string>> = {
  today: "the matchup — lineup, opponent and to-do list",
  schedule: "their season — week by week, and the trade deadline",
  fixtures: "the real games of the week",
  standings: "the league table",
  roster: "their roster",
  players: "the free agents",
}

/** What to call a subject where the conversation names it, and the facts about it. */
export type Briefed = readonly [name: string, facts: string]

/** One thing said: by the person, or by the model. */
export interface Turn {
  readonly role: "you" | "model"
  readonly text: string
}

/** A string as Python's `repr` writes it: single-quoted, unless it holds a single quote and no double one. */
export const pyRepr = (text: string): string => {
  const escaped = text.replaceAll("\\", "\\\\")
  return escaped.includes("'") && !escaped.includes('"') ? `"${escaped}"` : `'${escaped.replaceAll("'", "\\'")}'`
}

const taskText = (task: Action): string =>
  [`${task.title} (${task.urgency}, ${task.kind})`, task.reason, ...(task.when !== "" ? [`Deadline: ${task.when}`] : []), ...actionLines(task).map((line) => `- ${line}`)].join("\n")

/** The prompt's lines on the players `task` moves who are not on the roster; empty where it moves none. */
const candidatesOf = (context: CompetitionContext, task: Action): string => Briefing.candidates(context, new Set(task.players.map((p) => p.name)))

/** Everything the drawer shows about him, as lines. */
export const playerText = (detail: PlayerDetail): string => {
  const lines = [`${detail.name} — ${detail.position}, ${detail.team_name || detail.team}`]
  if (detail.headline !== "") lines.push(`${detail.headline} ${detail.headline_label}`.trim())
  if (detail.note !== "") lines.push(`Status: ${detail.note}`)
  for (const group of detail.groups) {
    lines.push(`${group.title}:`)
    lines.push(...group.stats.map((stat) => `- ${stat.label}: ${stat.value}`))
  }
  for (const table of detail.tables) {
    lines.push(`${table.title} (${table.columns.join(", ")}):`)
    lines.push(...table.rows.map((row) => `- ${row.label}: ${row.values.join(" | ")}`))
  }
  return lines.join("\n")
}

/** One line a player, in the table's own columns. */
export const cardsText = (cards: ReadonlyArray<PlayerCard>): string =>
  cards
    .map(
      (card) =>
        "- " +
        Object.entries(card.columns)
          .filter(([, v]) => v !== "")
          .map(([k, v]) => `${k}: ${v}`)
          .join(", "),
    )
    .join("\n")

/** The league page, section by section, leaving out whatever the platform does not have. */
export const scheduleText = (schedule: LeagueSchedule): string => {
  const standings = schedule.standings.map(
    (row) =>
      `${row.rank}. ${row.name}${row.is_mine ? " (you)" : ""} — ` +
      [row.record, row.points, row.playoffs !== "" ? `playoffs ${row.playoffs}` : ""].filter((part) => part !== "").join(", "),
  )
  const season = schedule.season.map(
    (row) =>
      `${row.label}${row.is_current ? " (now)" : ""}: ` + (row.opponent !== "" ? `vs ${row.opponent}` : "bye") + (row.result !== "" ? ` — ${row.result}` : ""),
  )
  const activity = schedule.activity.slice(0, ACTIVITY_SHOWN).map((row) => `${row.when} ${row.who}: ${row.what} ${row.detail}`.trim())
  return (
    Briefing.sections(
      schedule.headline.map((stat) => `${stat.label}: ${stat.value}`).join("\n"),
      Briefing.titled("STANDINGS", standings.join("\n")),
      Briefing.titled("YOUR SEASON", season.join("\n")),
      Briefing.titled("RECENT MOVES", activity.join("\n")),
    ) || "Nothing published for this league yet."
  )
}

/** The briefings of one competition's league: each to-do item, player and page, as the conversation is told it. */
export const make = (key: string, provider: Provider, stores: Stores.Stores) => {
  const build = (leagueId: string): Effect.Effect<CompetitionContext, Failure> =>
    provider.core.buildContext === undefined ? Effect.die("No prompt for this competition here") : provider.core.buildContext(leagueId)
  const judged = (leagueId: string) => stores.judgments.latest(Marks.scoutScope(key, leagueId))

  const task = (leagueId: string, itemKey: string): Effect.Effect<Briefed, Failure> =>
    Effect.gen(function* () {
      const context = yield* build(leagueId)
      const found = context.tasks.find((t) => t.key === itemKey)
      if (found === undefined) {
        yield* Effect.logInfo(`${key}: asked about an item the week no longer holds`)
        return yield* new SubjectGoneError({ detail: "That item is no longer on the list. Reload." })
      }
      const [item] = Marks.withVerdicts([found], yield* judged(leagueId)) as [Action]
      const verdict =
        item.verdict !== null
          ? `YOUR EARLIER VERDICT: ${item.verdict.decision} — ${item.verdict.reason}` +
            (item.stale ? " The item has changed since, so weigh it against the item as it now reads." : "")
          : ""
      const facts = Briefing.sections(
        context.situation,
        context.constraints,
        "THE ITEM:\n" + taskText(item),
        verdict,
        Briefing.titled("THE ROSTER", Briefing.roster(context)),
        // A pickup is on nobody's roster, so his line (form, return, teammates out) is a candidate's.
        Briefing.titled("THE PLAYERS IT ADDS", candidatesOf(context, item)),
      )
      return [`the to-do item ${pyRepr(item.title)}`, facts] as const
    })

  const player = (leagueId: string, playerId: string): Effect.Effect<Briefed, Failure> =>
    Effect.gen(function* () {
      const detail = yield* provider.core.player(leagueId, playerId)
      const roster = yield* provider.core.roster(leagueId)
      return [detail.name, Briefing.sections("THE PLAYER:\n" + playerText(detail), Briefing.titled("THE MANAGER'S ROSTER", cardsText(roster)))] as const
    })

  /** The week as its page shows it: the situation, and one to-do list with the last judgment's word in it. */
  const week = (leagueId: string) =>
    Effect.gen(function* () {
      const context = yield* build(leagueId)
      const last = yield* judged(leagueId)
      const items = Marks.withVerdicts(context.tasks, last).map(
        (t) => taskText(t) + (t.verdict !== null ? `\nYour verdict: ${t.verdict.decision} — ${t.verdict.reason}` : ""),
      )
      // A move the last judgment added is a row on the page like any other; only those still standing, as the page shows them.
      if (Option.isSome(last)) {
        for (const m of yield* standingMoves(last.value.answer.moves, context)) {
          items.push(
            `Suggested by your last judgment: ${m.action} ${m.player} (${m.position}, ${m.team})` +
              (m.replaces !== "" ? ` in place of ${m.replaces}` : "") +
              ` — ${m.metric}. ${m.rationale}`,
          )
        }
      }
      return Briefing.sections(
        context.situation,
        context.constraints,
        "THE TO-DO LIST, AS THE PAGE SHOWS IT:\n" + (items.join("\n\n") || "Nothing to do."),
        Option.isSome(last) ? `YOUR PLAN FOR THE WEEK: ${last.value.answer.strategy}` : "",
        Briefing.titled("THE ROSTER", Briefing.roster(context)),
      )
    })

  const page = (leagueId: string, name: string): Effect.Effect<Briefed, Failure> =>
    Effect.gen(function* () {
      const called = PAGE_NAMES[name]
      // A page with no league facts behind it: saying which it is still tells the model where the manager is looking.
      if (called === undefined) return [`the ${name} page`, ""] as const
      let facts: string
      if (name === "today") facts = yield* week(leagueId)
      else if (name === "standings" || name === "schedule" || name === "fixtures") facts = scheduleText(yield* provider.core.schedule(leagueId))
      else if (name === "roster") {
        // The table, and what each row rests on (role, matchup, news), which its columns cannot carry.
        facts = Briefing.sections(
          Briefing.titled("THE MANAGER'S ROSTER", cardsText(yield* provider.core.roster(leagueId))),
          Briefing.titled("WHAT EACH RESTS ON", Briefing.roster(yield* build(leagueId))),
        )
      } else {
        const pool = yield* provider.core.freeAgents(leagueId, Order.playerQuery({ limit: FREE_AGENTS_SHOWN }))
        facts = `THE BEST ${pool.players.length} FREE AGENTS OF ${pool.total}:\n` + cardsText(pool.players)
      }
      return [called, `THE PAGE — ${called.toUpperCase()}:\n${facts}`] as const
    })

  /** What to call `subject`, and the facts about it. */
  const brief = (leagueId: string, subject: Subject): Effect.Effect<Briefed, Failure> =>
    subject.kind === "task" ? task(leagueId, subject.key) : subject.kind === "player" ? player(leagueId, subject.key) : page(leagueId, subject.key)

  return { brief }
}

/**
 * A conversation that follows the manager from page to page: each question
 * names what is on screen, and whatever has not been briefed yet rides with
 * it, once. Nothing counts as briefed, nor is the question kept as a turn,
 * until the model has answered. One question at a time: a second waits for
 * the first, so each is asked with the history the first left.
 */
export const assistant = (brief: (subject: Subject) => Effect.Effect<Briefed, Failure>) =>
  Effect.gen(function* () {
    const state = yield* Ref.make({
      history: [] as ReadonlyArray<HistoryTurn>,
      briefed: new Map<string, string>() as ReadonlyMap<string, string>,
      turns: [] as ReadonlyArray<Turn>,
    })
    const one = yield* Semaphore.make(1)
    const ask = (message: string, onScreen: ReadonlyArray<Subject>): Effect.Effect<ReadonlyArray<Turn>, Failure | AiFailure, AnalysisModel> =>
      one.withPermits(1)(
        Effect.gen(function* () {
          const ai = yield* AnalysisModel
          const now = yield* Ref.get(state)
          const sections: Array<string> = now.history.length === 0 ? [ROLE] : []
          const fresh = new Map<string, string>()
          const names: Array<string> = []
          for (const subject of onScreen) {
            const seen = `${subject.kind}\u0000${subject.key}`
            let name = now.briefed.get(seen) ?? fresh.get(seen)
            if (name === undefined) {
              const [called, facts] = yield* brief(subject)
              sections.push(facts)
              fresh.set(seen, called)
              name = called
            }
            names.push(name)
          }
          sections.push(`ON SCREEN NOW: ${names.join("; ") || "no page of this league"}`, `QUESTION: ${message}`)
          const sent = Briefing.sections(...sections)
          const answer = yield* ai.reply(now.history, sent)
          const next = yield* Ref.updateAndGet(state, (was) => ({
            history: [...was.history, { role: "user" as const, text: sent }, { role: "model" as const, text: answer }],
            briefed: new Map([...was.briefed, ...fresh]),
            turns: [...was.turns, { role: "you" as const, text: message }, { role: "model" as const, text: answer }],
          }))
          return next.turns
        }),
      )
    return { ask, turns: Effect.map(Ref.get(state), (now) => now.turns) }
  })

export type Assistant = Effect.Success<ReturnType<typeof assistant>>
