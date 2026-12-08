import { Context, Duration, Schedule } from "effect"

/**
 * How a platform call that failed transiently is tried again: `RetryPolicy` in
 * `platforms/retry.py`, three attempts with an exponential wait from two
 * seconds. A test provides `NO_WAIT`, which keeps the attempts and drops the waiting.
 */
export const RetryPolicy = Context.Reference<{ readonly schedule: Schedule.Schedule<Duration.Duration>; readonly times: number }>(
  "@fo/platforms/RetryPolicy",
  { defaultValue: () => ({ schedule: Schedule.exponential("2 seconds"), times: 2 }) },
)

export const NO_WAIT = { schedule: Schedule.exponential(Duration.zero), times: 2 }
