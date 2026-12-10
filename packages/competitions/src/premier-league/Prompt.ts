import { type Action, type CompetitionContext, Py, taskId } from "@fo/domain"
import { Fpl } from "@fo/platforms"
import { taskLines } from "../shared/Tasks"
import { note } from "../shared/Untouchables"
import { leagueOf, standing } from "./League"
import { affordableTransfers, captain, type Lineup, players, pointsWithCaptain, type Roster, starters, transferCost, type Transfer, TRANSFER_HIT } from "./Rules"
import { fixtureText } from "./Views"
import { headline } from "./Week"
import { HORIZON, type Valuation } from "./Worth"

/**
 * A Fantasy Premier League gameweek rendered as the text a model reads
 * (`premier_league/prompt.py`). Everything here turns state already gathered
 * into prose, and none of it decides anything: the provider fetches and the
 * prompt describes.
 */

/** The shortlist a prompt carries: every line is resent on every turn of the follow-up chat. */
export const MARKET_LIMIT = 20
export const TRANSFER_LIMIT = 10

export const NOTHING_TO_DO = "- Nothing: the squad asks for no move this gameweek.\n"

interface Parts {
  readonly situation: string
  readonly constraints: string
  readonly lineup: string
  readonly bench: string
  readonly tasks: string
  readonly fixtures: string
  readonly transfers: string
  readonly market: string
  readonly freeTransfers: number
}

/** `FPL_SCOUT_PROMPT`, filled. */
export const FPL_SCOUT_PROMPT = (parts: Parts): string => `
You are an elite Fantasy Premier League manager.
Produce a concise, high-impact report for the gameweek that is still open.

LEAGUE RULES:
- One squad of 15: 2 GKP, 5 DEF, 5 MID, 3 FWD, at most 3 players from any one club.
- Eleven of the 15 start. A legal formation needs 1 GKP, 3-5 DEF, 2-5 MID, 1-3 FWD.
- The captain scores double. That is the single highest-leverage decision of the week.
- Transfers beyond the free allowance cost 4 points each, deducted from the gameweek score.
- A benched player scores nothing unless a starter does not play and the auto-subs reach them.
- Fixture difficulty runs 1 (easiest) to 5 (hardest), assigned by the game.

HOW PLAYERS ARE VALUED:
- "worth" is expected points this gameweek: recent points per match (settled toward the season's) beside
  an outlook, each scaled by fixture difficulty, with a quarter from underlying numbers (xG/xA, clean-sheet
  odds, saves, bonus, defensive contributions), summed over every fixture (double gameweeks count both,
  blanks 0), times the chance of playing and up to a tenth for steady minutes.
- FPL's own "xPts" (ep_next) currently repeats its form figure, so it counts only where it differs.
- "next ${HORIZON}" is worth summed over this gameweek and the ${HORIZON - 1} after it: what a transfer is weighed on.

${parts.situation}

${parts.constraints}

YOUR CURRENT ELEVEN (as set for the last completed gameweek):
${parts.lineup}

BENCH (in substitution order; the goalkeeper can only replace a goalkeeper):
${parts.bench}

TO DO — WHAT THE NUMBERS ALREADY SAY NEEDS DECIDING:
- Computed from the squad, not estimated: lineup swaps over every legal formation, the armband,
  the bench order, transfers within the bank and free transfers, and chips about to expire.
- The manager sees this list; your verdicts appear beside it, so judge these items rather than restating them.
${parts.tasks}

FIXTURES THIS GAMEWEEK FOR THE CLUBS YOU OWN:
${parts.fixtures}

AFFORDABLE TRANSFERS (best upgrade per squad player, within the bank, by worth over the next ${HORIZON}):
- Each cost is the incoming price less the outgoing player's selling price, which keeps only
  half of any rise since he was bought.
${parts.transfers}

TOP AVAILABLE PLAYERS BY WORTH (not in your squad):
${parts.market}

YOUR TASK:
1. Read the situation: overall rank, mini-league position, and what this gameweek turns on.
2. Give a verdict on every TO DO item, by its id: AGREE to make it, OVERRULE when news, role or
   fixtures say otherwise, WAIT when it turns on news due before the deadline. Never repeat a
   TO DO item as a move.
3. Add only moves the list does not already make: a captain you rate over the list's, a transfer
   it missed. At most ${parts.freeTransfers} free transfer(s) in all; a points hit only if the gain
   clearly beats the 4-point cost, and say so explicitly.
4. Skip any move you would not actually make. Three good moves beat six padded ones.

Return your analysis in the required structured form. Field guidance:
- situation: rank, mini-league standing, and the decision this week hinges on.
- focus: short labels — 'captaincy', 'DEF fixtures', 'Haaland doubt'.
- verdicts: exactly one per TO DO item, \`task\` set to its id ('${taskId(1)}'). Empty if the list is empty.
- moves: action CAPTAIN, START, BENCH, TRANSFER or MONITOR. Put the number in \`metric\`
  with its unit — '6.2 pts', '£8.5m, +1.4 pts over 4', 'fixture difficulty 2'. Pair every
  TRANSFER with the player it \`replaces\`.
- Be specific and tactical. Do not restate the inputs.
`

/** What `build` reads: the gameweek gathered by the provider. */
export interface Inputs {
  readonly leagueId: string
  readonly entry: Fpl.Entry
  readonly upcoming: Fpl.Gameweek
  readonly roster: Roster
  /** Everybody buyable, best worth first. */
  readonly market: ReadonlyArray<Fpl.Player>
  readonly value: Valuation
  /** The eleven `value` picks. */
  readonly best: Lineup
  readonly allowance: number
  readonly fixtures: ReadonlyMap<string, ReadonlyArray<Fpl.Opponent>>
  readonly selling: ReadonlyMap<number, number>
  /** The to-do list as the page shows it, numbered here so a verdict can name its item. */
  readonly tasks: ReadonlyArray<Action>
  /** Nobody here, by element id, is offered for sale. */
  readonly untouchable: ReadonlySet<string>
}

/** `[name, line]` pairs keyed by name as a Python dict keeps them: a repeated name keeps its first place and its last line. */
const byName = (pairs: Iterable<readonly [string, string]>): Array<readonly [string, string]> => [...new Map(pairs)]

/** The scouting prompt, and the parts it was assembled from. */
export const build = (inputs: Inputs): CompetitionContext => {
  const { roster, value, best, allowance, upcoming, entry } = inputs
  const squad = roster.squad
  const mine = players(roster)
  const eleven = starters(roster)
  const armband = captain(roster)
  const currentPoints = pointsWithCaptain(eleven, armband, value)

  const owned = new Set(mine.map((p) => p.id))
  const market = byName(inputs.market.filter((p) => !owned.has(p.id) && p.minutes > 0).map((p) => [p.name, marketLine(p, value)] as const)).slice(0, MARKET_LIMIT)

  const transfers = affordableTransfers(mine, inputs.market, squad.bank, {
    selling: inputs.selling,
    limit: TRANSFER_LIMIT,
    value: value.horizon,
    keep: inputs.untouchable,
  })
  const kept = new Set(mine.filter((p) => inputs.untouchable.has(String(p.id))).map((p) => p.name))

  const situation = situationOf(entry, inputs.leagueId, squad, upcoming.name, upcoming.averageScore)
  const constraints = [constraintsOf(squad, allowance, best, currentPoints), ...note(kept).map((line) => `- ${line}`)].join("\n")
  const names = new Map([...mine, ...inputs.market].map((p) => [String(p.id), p.name] as const))
  const listed = taskLines(inputs.tasks)
  const bench = roster.picked.filter(([pick]) => !Fpl.isStarting(pick)).map(([, player]) => player)

  return {
    headline: headline(squad, allowance, best, currentPoints, upcoming, value),
    prompt: FPL_SCOUT_PROMPT({
      situation,
      constraints,
      lineup: eleven.map((p) => squadLine(p, value, p === armband)).join("") || "- (no eleven set)\n",
      bench: bench.map((p) => squadLine(p, value)).join("") || "- (none)\n",
      tasks: listed || NOTHING_TO_DO,
      fixtures: fixtureLines(inputs.fixtures),
      transfers: transferLines(transfers),
      market: market.map(([, line]) => line).join("") || "- (none)\n",
      freeTransfers: allowance,
    }),
    situation,
    constraints,
    extra: `TO DO:\n${listed || NOTHING_TO_DO}`,
    rosterLines: byName(mine.map((p) => [p.name, squadLine(p, value)] as const)),
    candidateLines: market,
    tasks: inputs.tasks,
    worth: {},
    listed: new Set(
      inputs.tasks.flatMap((task) => [task.player_id, task.replaces, task.drop].flatMap((pid) => (names.has(pid) ? [names.get(pid)!] : []))),
    ),
    untouchable: kept,
  }
}

/** Rank, mini-league standing and money, as the prompt's opening block. */
const situationOf = (entry: Fpl.Entry, leagueId: string, squad: Fpl.Squad, gameweekName: string, average: number): string => {
  const lines = [
    `TEAM: ${entry.name} (${entry.manager})`,
    `GAMEWEEK: ${gameweekName}` + (average ? `, average score last time ${average}` : ""),
    `OVERALL: ${entry.overallPoints} points, rank ${Py.grouped(entry.overallRank)}`,
  ]
  const league = leagueOf(entry, leagueId)
  if (league !== null) lines.push(`MINI-LEAGUE: ${league.name} — ${standing(league)}`)
  lines.push(`MONEY: ${Fpl.asMillions(squad.bank)} in the bank, squad worth ${Fpl.asMillions(squad.value)}`)
  if (squad.pointsOnBench) lines.push(`LAST GAMEWEEK: ${squad.pointsOnBench} points were left on the bench.`)
  return lines.join("\n") + "\n"
}

/** What the manager can actually do this week, and what it is worth. */
const constraintsOf = (squad: Fpl.Squad, allowance: number, best: Lineup, currentPoints: number): string => {
  const current = Py.round(currentPoints, 1)
  const gain = Py.round(best.points - current, 1)
  const lines = [
    `FREE TRANSFERS: ${allowance}. Each extra transfer costs ${TRANSFER_HIT} points.`,
    `BANK: ${Fpl.asMillions(squad.bank)}.`,
    `- The eleven as set expects ${Py.fixed(current, 1)} points with its captain doubled.`,
    `- The best legal eleven is a ${best.formation} expecting ${Py.fixed(best.points, 1)} with the captain doubled` +
      (gain > 0 ? `, ${Py.fixed(gain, 1)} more than the current shape.\n` : ".\n"),
    "- A start/sit change is free. A transfer is not, so it has to beat the alternative by " +
      "enough to be worth the allowance.",
  ]
  if (squad.activeChip) lines.unshift(`CHIP PLAYED LAST GAMEWEEK: ${squad.activeChip}.`)
  return lines.join("\n")
}

/** 'worth 7.6 (vs FUL (2)), next 4 27.5, 6.6 pts/match, FPL xPts 4.0': what he is weighed on, and its parts. */
const worthText = (player: Fpl.Player, value: Valuation): string => {
  const found = value.of(player)
  if (found === undefined) return `FPL xPts ${Py.fixed(player.expectedPoints, 1)}`
  const form = found.form !== null ? `, ${Py.fixed(found.form, 1)} pts/match` : ""
  return (
    `worth ${Py.fixed(found.week, 1)} (${fixtureText(found.fixtures)}), next ${HORIZON} ${Py.fixed(found.horizon, 1)}` +
    `${form}, FPL xPts ${Py.fixed(player.expectedPoints, 1)}`
  )
}

const flagOf = (player: Fpl.Player): string => {
  const flag = Fpl.availability(player)
  return flag ? ` [${flag}]` : ""
}

const squadLine = (player: Fpl.Player, value: Valuation, isCaptain = false): string =>
  `- ${player.name}${isCaptain ? " (C)" : ""} (${player.position}, ${player.team}, ${Fpl.asMillions(player.cost)})` +
  `${flagOf(player)}: ${worthText(player, value)}, ${player.totalPoints} pts this season\n`

const marketLine = (player: Fpl.Player, value: Valuation): string =>
  `- ${player.name} (${player.position}, ${player.team}, ${Fpl.asMillions(player.cost)})${flagOf(player)}: ` +
  `${worthText(player, value)}, ${Py.fixed(player.expectedGoalInvolvements, 2)} xGI, ` +
  `owned by ${Py.fixed(player.selectedBy, 1)}%\n`

const transferLines = (transfers: ReadonlyArray<Transfer>): string =>
  transfers.length === 0
    ? "- (nothing in the bank buys an upgrade)\n"
    : transfers
        .map((t) => {
          const cost = transferCost(t)
          return (
            `- ${t.incoming.name} (${t.incoming.position}, ${t.incoming.team}, ${Fpl.asMillions(t.incoming.cost)}) ` +
            `for ${t.out.name} (sells for ${Fpl.asMillions(t.sale)}): +${Py.fixed(t.gain, 1)} pts over ${HORIZON}, ` +
            `${cost > 0 ? "costs" : "frees"} ${Fpl.asMillions(Math.abs(cost))}\n`
          )
        })
        .join("")

/**
 * Each owned club's next match and how hard the game rates it. A club with no
 * fixture is a blank gameweek, every player of theirs scoring nothing, which
 * is stated rather than omitted.
 */
const fixtureLines = (fixtures: ReadonlyMap<string, ReadonlyArray<Fpl.Opponent>>): string =>
  [...fixtures]
    .map(([club, matches]) => {
      if (matches.length === 0) return `- ${club}: no fixture — blank gameweek, every ${club} player scores 0.\n`
      const rendered = matches.map((m) => `${m.home ? "vs" : "at"} ${m.club} (difficulty ${m.difficulty})`).join(", ")
      return `- ${club}: ${rendered}${matches.length > 1 ? " — double gameweek" : ""}\n`
    })
    .join("") || "- (none)\n"
