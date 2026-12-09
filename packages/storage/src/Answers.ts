import { Remembered } from "@fo/domain"
import type { DiskCache } from "@fo/platforms"
import { Duration, type Effect, type Option, type Schema } from "effect"
import * as KeptStore from "./KeptStore"

/**
 * Every kept model answer: `storage/answers.py`. One entry per scope,
 * replaced on each new answer, since only the latest is read. Kept for a week,
 * as long as a fantasy week's answers mean anything.
 */

export const KEEP_FOR = Duration.days(7)

/** A kept answer to a question whose answer reads as `answer`. */
export type Kept<A, I> = Schema.Codec<
  { readonly answer: A; readonly inputs: string; readonly answered_at: string },
  { readonly answer: I; readonly inputs: string; readonly answered_at: string }
>

export const make = (cache: DiskCache.DiskCache) => {
  const store = <A, I>(answer: Schema.Codec<A, I>) =>
    KeptStore.make(cache, { schema: Remembered(answer) as Kept<A, I>, keepFor: KEEP_FOR, formerNames: true })
  return {
    /** The answer kept under `scope`, current or not. */
    latest: <A, I>(scope: string, answer: Schema.Codec<A, I>): Effect.Effect<Option.Option<Kept<A, I>["Type"]>, KeptStore.KeptUnreadableError> =>
      store(answer).read(scope),
    save: <A, I>(scope: string, answer: Schema.Codec<A, I>, remembered: Kept<A, I>["Type"]) => store(answer).write(scope, remembered),
  }
}
