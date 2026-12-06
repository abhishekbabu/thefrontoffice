/** When a to-do item locks, as its row says it, and the clock that keeps that current. */
import { Subscription } from "@effect/ui";
import { Effect, Queue, Stream } from "effect";

const MINUTE_MS = 60_000;

/**
 * The time now, at once and then each minute, as `tick` words it: what keeps a countdown counting.
 *
 * A browser interval rather than a `Schedule`: the stream primitives here are the ones the Router already
 * loads, so a countdown costs the first paint nothing.
 */
export function everyMinute<M>(tick: (now: number) => M) {
  return Subscription.make("minute", [], () =>
    Stream.callback<number>((queue) =>
      Effect.acquireRelease(
        Effect.sync(() => {
          Queue.offerUnsafe(queue, Date.now());

          return setInterval(() => Queue.offerUnsafe(queue, Date.now()), MINUTE_MS);
        }),
        (interval) => Effect.sync(() => clearInterval(interval)),
      ),
    ).pipe(Stream.map(tick)),
  );
}

/** How far ahead a lock is counted down to; beyond it the item's own label already says the day. */
const NEAR_LOCK_MS = 24 * 60 * MINUTE_MS;

/**
 * When a to-do item locks, as its row says it: "Kickoff in 2h 15m" while the lock is near, "Locked" once it
 * has passed, and `when`, the item's own label, while it is further off or not known to the minute. The state
 * is in the words, so a row needs no color to say it.
 */
export function lockLabel(deadline: { at: string; locks: string } | null, when: string, now: number): string {
  if (deadline === null) return when;

  const left = Date.parse(deadline.at) - now;

  if (left <= 0) return "Locked";

  if (left > NEAR_LOCK_MS) return when;

  // Rounded up, so the last minute reads "1m" rather than nothing.
  const total = Math.ceil(left / MINUTE_MS);
  const hours = Math.floor(total / 60);
  const minutes = total % 60;
  const span = hours === 0 ? `${minutes}m` : minutes === 0 ? `${hours}h` : `${hours}h ${minutes}m`;

  return `${deadline.locks.charAt(0).toUpperCase()}${deadline.locks.slice(1)} in ${span}`;
}
