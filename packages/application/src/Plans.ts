/**
 * Moves the manager has planned for a later day, and the to-do item each
 * becomes on it (`application/plans.py`). A move overtaken before its day is
 * marked void with why, read against the rosters on every listing and never
 * kept; a move carried out is done, from the decision log or the rosters.
 * Offered from the day before, so a league's clock either side of midnight
 * still has it by its day.
 */
import {
  type Action,
  type Failure,
  type LoggedMove,
  Make,
  type PlannedMove,
  type PlayerCard,
  type PlayerDetail,
  Py,
  type RosterPlan,
  Stores,
} from "@fo/domain"
import { DateTime, Effect } from "effect"

/** What a planned move's to-do key starts with, so a decision on it is kept as on any other item. */
export const PLAN_KEY = "plan"

export const planScope = (key: string, leagueId: string) => Stores.scope("plans", key, leagueId)

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] as const
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] as const

/** An ISO day `days` later. */
const plusDays = (day: string, days: number): string =>
  DateTime.formatIsoDateUtc(DateTime.add(DateTime.makeUnsafe(`${day}T00:00:00Z`), { days }))

/** 'Wed 10 Dec': `f"{day:%a} {day.day} {day:%b}"`. */
export const dayLabel = (day: string): string => {
  const [year, month, date] = day.split("-").map(Number) as [number, number, number]
  const weekday = DateTime.getPartUtc(DateTime.makeUnsafe({ year, month, day: date }), "weekDay")
  return `${WEEKDAYS[weekday]} ${date} ${MONTHS[month - 1]}`
}

/** 'Drop Austin Reaves', 'Add Paul Reed, drop Austin Reaves': the move, as an instruction. */
export const title = (move: PlannedMove): string => {
  const parts = [
    ...(move.add_id !== "" ? [`add ${move.add_name || move.add_id}`] : []),
    ...(move.drop_id !== "" ? [`drop ${move.drop_name || move.drop_id}`] : []),
  ]
  const said = parts.join(", ")
  return said.slice(0, 1).toUpperCase() + said.slice(1)
}

/** A planned move as the to-do list shows it: the competition's own roster move, due on its day. */
export const action = (move: PlannedMove, kind: "waiver" | "transfer"): Action =>
  Make.action({
    kind,
    urgency: "soon",
    key: `${PLAN_KEY}:${move.move_id}`,
    title: title(move),
    reason: move.returning !== "" ? `Planned for when ${move.returning} is back.` : "Planned for this day.",
    when: dayLabel(move.day),
    player_id: move.add_id || move.drop_id,
    drop: move.add_id !== "" ? move.drop_id : "",
  })

/** Whether the rosters show `move` made: his drop gone, where it has one, and his add held, where it has one. */
export const carried = (move: PlannedMove, yours: ReadonlySet<string>): boolean =>
  (move.drop_id === "" || !yours.has(move.drop_id)) && (move.add_id === "" || yours.has(move.add_id))

/** Whose roster and drawers a move is read against, and the moves the decision log saw made. */
export interface Rosters {
  readonly roster: (leagueId: string) => Effect.Effect<ReadonlyArray<PlayerCard>, Failure>
  readonly player: (leagueId: string, playerId: string) => Effect.Effect<PlayerDetail, Failure>
  readonly made: (leagueId: string) => Effect.Effect<ReadonlyArray<LoggedMove>>
}

/** One competition's planned moves: `RosterPlans`. */
export const make = (
  store: Stores.RosterPlanStore,
  key: string,
  untouchable: (leagueId: string) => Effect.Effect<ReadonlyArray<string>>,
  move: "waiver" | "transfer",
  rosters: Rosters,
) => {
  const today = Effect.map(DateTime.now, DateTime.formatIsoDateUtc)

  /** The day each planned move's to-do item was seen made, by the move's id. */
  const logged = (leagueId: string) =>
    Effect.map(rosters.made(leagueId), (made) => {
      const prefix = `${PLAN_KEY}:`
      return new Map(
        made.flatMap((m) => (m.key.startsWith(prefix) && m.made_at !== null ? [[m.key.slice(prefix.length), m.made_at.slice(0, 10)] as const] : [])),
      )
    })

  const whyVoid = (leagueId: string, planned: PlannedMove, yours: ReadonlySet<string>) =>
    Effect.gen(function* () {
      if (planned.drop_id !== "" && !yours.has(planned.drop_id)) return `${planned.drop_name || planned.drop_id} is no longer on your roster.`
      if (planned.add_id === "") return ""
      if (yours.has(planned.add_id)) return `${planned.add_name || planned.add_id} is on your roster already.`
      const detail = yield* Effect.result(rosters.player(leagueId, planned.add_id))
      if (detail._tag === "Failure") {
        yield* Effect.logWarning(`${key}: reading planned add ${planned.add_id} as open, his drawer will not load: ${detail.failure.detail}`)
        return ""
      }
      // `owner` is empty where any number of managers can hold one player, which no rival's pick undoes.
      return detail.success.owner !== "" && !detail.success.available ? `${detail.success.name} is on ${detail.success.owner}.` : ""
    })

  /** `moves`, each made marked done with its day, and each overtaken marked void with why. */
  const voided = (leagueId: string, moves: ReadonlyArray<PlannedMove>) =>
    Effect.gen(function* () {
      if (moves.length === 0) return moves
      const seen = yield* logged(leagueId)
      const marked = moves.map((m) => ({ ...m, done: seen.get(m.move_id) ?? null }))
      const roster = yield* Effect.result(rosters.roster(leagueId))
      if (roster._tag === "Failure") {
        yield* Effect.logWarning(`${key}: reading no plan as void, the roster will not load: ${roster.failure.detail}`)
        return marked
      }
      const yours = new Set(roster.success.map((card) => card.player_id))
      const day = yield* today
      return yield* Effect.forEach(marked, (m) =>
        m.done !== null
          ? Effect.succeed(m)
          : m.day <= day && carried(m, yours)
            ? Effect.succeed({ ...m, done: m.day })
            : Effect.map(whyVoid(leagueId, m, yours), (why) => ({ ...m, void: why })),
      )
    })

  const sorted = (moves: ReadonlyArray<PlannedMove>) => Py.sorted(moves, (m) => m.day)

  /** Every move planned in `leagueId`, soonest first, each marked done or void. */
  const listed = (leagueId: string): Effect.Effect<RosterPlan> =>
    Effect.gen(function* () {
      const moves = sorted(yield* store.moves(planScope(key, leagueId)))
      return { moves: yield* voided(leagueId, moves), move }
    })

  /** Each planned move whose day has come, or comes tomorrow, as a to-do item; none void, done or dropping an untouchable. */
  const due = (leagueId: string) =>
    Effect.gen(function* () {
      const horizon = plusDays(yield* today, 1)
      const held = new Set(yield* untouchable(leagueId))
      const found: Array<PlannedMove> = []
      for (const m of sorted(yield* store.moves(planScope(key, leagueId)))) {
        if (m.day > horizon) continue
        if (held.has(m.drop_id)) {
          yield* Effect.logInfo(`${key}: holding back a plan that drops untouchable ${m.drop_id}`)
          continue
        }
        found.push(m)
      }
      return (yield* voided(leagueId, found)).filter((m) => m.void === "" && m.done === null).map((m) => action(m, move))
    })

  return { listed, due }
}
