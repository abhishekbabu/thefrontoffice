import type { Asking } from "@fo/application"
import { assert, describe, it } from "@effect/vitest"
import { Effect, Option } from "effect"
import { Chats } from "./Chats"

const conversation = (name: string) => ({ ask: () => Effect.die(name), turns: Effect.succeed([]) }) as unknown as Asking.Assistant

describe("the conversations held", () => {
  it.effect("drops the least recently used past the limit, a conversation asked since counting as used", () =>
    Effect.gen(function* () {
      const chats = yield* Chats
      const first = yield* chats.remember(conversation("first"))
      const second = yield* chats.remember(conversation("second"))
      yield* chats.find(first)
      const third = yield* chats.remember(conversation("third"))

      assert.isTrue(Option.isSome(yield* chats.find(first)))
      assert.isTrue(Option.isNone(yield* chats.find(second)))
      assert.isTrue(Option.isSome(yield* chats.find(third)))
      assert.notStrictEqual(first, third)
    }).pipe(Effect.provide(Chats.layer(2))),
  )
})
