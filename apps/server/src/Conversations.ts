/**
 * The model's judgment of the week and the conversations beside a league
 * (`routes/judgment.py`, `routes/chat.py`): answered here for every entry
 * whose provider renders its own prompt (`buildContext`), and relayed to the
 * Python app for the rest. A conversation lives where it was opened: a chat id
 * this server does not hold is asked of the Python app, which answers it if
 * it opened it and says it expired otherwise.
 */
import { Api } from "@fo/api"
import { Asking, Scouting } from "@fo/application"
import { AnalysisModel, type Failure, type Provider } from "@fo/domain"
import { Routed, Vendors } from "@fo/llm"
import { Effect, Option } from "effect"
import type { HttpMethod } from "effect/http"
import { HttpApiBuilder } from "effect/http-api"
import { Chats } from "./Chats"
import { failure } from "./Failures"
import { Kept } from "./Kept"
import { Registry } from "./Registry"
import { Relay } from "./Relay"
import { Serve } from "./Serve"
import { type V1Request, v1League, v1Path } from "./V1"

interface LeagueParams {
  readonly competition: string
  readonly platform: string
  readonly league_id: string
}

const v1 = (method: HttpMethod.HttpMethod, path: string, body?: unknown): V1Request => ({ method, path, ...(body === undefined ? {} : { body }) })

const at = (params: LeagueParams, ...rest: ReadonlyArray<string>) => v1Path(...v1League(params), ...rest)

/** Where the provider renders its own prompt, what to do with it; none sends the request to the Python app. */
const prompted = <A>(provider: Provider, answer: () => Effect.Effect<A, Failure>): Option.Option<Effect.Effect<A, Failure>> =>
  provider.core.buildContext === undefined ? Option.none() : Option.some(answer())

export const JudgmentLive = HttpApiBuilder.group(
  Api,
  "judgment",
  Effect.fnUntraced(function* (handlers) {
    const { serve } = yield* Serve
    const registry = yield* Registry
    const kept = yield* Kept
    const ai = yield* AnalysisModel
    const engine = (params: LeagueParams, provider: Provider) =>
      Scouting.make(Option.getOrThrow(registry.find(params.competition, params.platform)).key, provider, kept)
    return handlers.handleAll({
      latest: (r) =>
        serve(r, "judgment.latest", (provider) => prompted(provider, () => engine(r.params, provider).latest(r.params.league_id)), v1("GET", at(r.params, "judgment"))),
      // v2 answers with the judgment as the week page reads it back, so the client reads one shape.
      judge: (r) =>
        serve(
          r,
          "judgment.judge",
          (provider) =>
            prompted(provider, () =>
              Effect.gen(function* () {
                const scout = engine(r.params, provider)
                yield* scout.report(r.params.league_id)
                const judged = yield* scout.latest(r.params.league_id)
                // Just kept, so there: a store that would not keep it has failed the report already.
                return judged!
              }).pipe(Effect.provideService(AnalysisModel, ai)),
            ),
          v1("POST", at(r.params, "judgment")),
          // v1 answers a judgment with its report alone: the judgment is read back after it.
          v1("GET", at(r.params, "judgment")),
        ),
    })
  }),
)

export const ChatLive = HttpApiBuilder.group(
  Api,
  "chat",
  Effect.fnUntraced(function* (handlers) {
    const { relay } = yield* Relay
    const { serve } = yield* Serve
    const registry = yield* Registry
    const kept = yield* Kept
    const chats = yield* Chats
    const ai = yield* AnalysisModel
    return handlers.handleAll({
      // Briefed on nothing yet: each question says what is on screen, and is briefed on what it has not seen.
      open: (r) =>
        serve(
          r,
          "chat.open",
          (provider) =>
            prompted(provider, () =>
              Effect.gen(function* () {
                if (!(yield* ai.available)) return yield* Routed.unavailable(Vendors.SETTINGS)
                const entry = Option.getOrThrow(registry.find(r.params.competition, r.params.platform))
                // Each briefing opens the league afresh, so a conversation days old is told the week as it is now.
                const assistant = yield* Asking.assistant((subject) =>
                  Effect.flatMap(entry.open, (current) => Asking.make(entry.key, current, kept).brief(r.params.league_id, subject)),
                )
                return { chat_id: yield* chats.remember(assistant) }
              }),
            ),
          v1("POST", at(r.params, "chats")),
        ),
      turns: (r) =>
        Effect.flatMap(chats.find(r.params.chat_id), (found) =>
          Option.isSome(found) ? found.value.turns : relay(r, v1("GET", v1Path("api", "chats", r.params.chat_id))),
        ),
      ask: (r) =>
        Effect.flatMap(chats.find(r.params.chat_id), (found) =>
          Option.isSome(found)
            ? found.value.ask(r.payload.message, r.payload.on_screen ?? []).pipe(
                Effect.provideService(AnalysisModel, ai),
                Effect.catch((error) => Effect.succeed(failure(error))),
              )
            : relay(r, v1("POST", v1Path("api", "chats", r.params.chat_id, "turns"), r.payload)),
        ),
    })
  }),
)
