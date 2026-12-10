import type { Asking } from "@fo/application"
import { ChatExpiredError } from "@fo/domain"
import { Context, Effect, Layer, Option, Ref } from "effect"
import { randomUUID } from "node:crypto"

/**
 * The conversations this server holds, by id, the least recently used
 * dropped past `MAX_CHATS` (`routes/state.py` `Chats`). A conversation is
 * live state, so it stays here and the client refers to it by id; one dropped
 * answers as one never opened, `chat_expired`, the client's cue to open
 * another. In process, because this serves one person on one machine.
 */

/** Conversations held at once: each carries its whole history, resent to the model every turn. */
export const MAX_CHATS = 64

export class Chats extends Context.Service<
  Chats,
  {
    /** Hold `assistant`, under a new id. */
    readonly remember: (assistant: Asking.Assistant) => Effect.Effect<string>
    /** The conversation under `chatId`, now the most recently used; none where this server does not hold it. */
    readonly find: (chatId: string) => Effect.Effect<Option.Option<Asking.Assistant>>
  }
>()("@fo/server/Chats") {
  static readonly layer = (limit = MAX_CHATS) =>
    Layer.effect(
      Chats,
      Effect.gen(function* () {
        // A Map keeps insertion order: the first key is the least recently used.
        const open = yield* Ref.make<ReadonlyMap<string, Asking.Assistant>>(new Map())
        return {
          remember: (assistant) =>
            Effect.gen(function* () {
              const chatId = randomUUID().replaceAll("-", "")
              yield* Ref.update(open, (held) => {
                const next = new Map([...held, [chatId, assistant]])
                for (const oldest of next.keys()) {
                  if (next.size <= limit) break
                  next.delete(oldest)
                }
                return next
              })
              return chatId
            }),
          find: (chatId) =>
            Ref.modify(open, (held) => {
              const found = held.get(chatId)
              if (found === undefined) return [Option.none(), held]
              const next = new Map(held)
              next.delete(chatId)
              next.set(chatId, found)
              return [Option.some(found), next]
            }),
        }
      }),
    )
}

/** A conversation this server does not hold: it restarted since, or dropped it as the oldest. */
export const expired = () => new ChatExpiredError({ detail: "Conversation expired." })
