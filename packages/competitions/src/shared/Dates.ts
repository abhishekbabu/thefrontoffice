import { DateTime } from "effect"

/**
 * Dates the way a person reads them, on every platform (`competitions/dates.py`).
 * Built here rather than asked of a formatter, which differs by machine.
 */

export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"] as const
export const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] as const

/** A calendar day: what a `date` is in Python, read off the wire's `YYYY-MM-DD`. */
export interface Day {
  readonly year: number
  readonly month: number
  readonly day: number
}

const leap = (year: number) => (year % 4 === 0 && year % 100 !== 0) || year % 400 === 0

const DAYS_IN = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31] as const

/** A day that exists, or none: `date(year, month, day)`, which refuses a 31st of April. */
export const day = (year: number, month: number, dayOfMonth: number): Day | null => {
  if (month < 1 || month > 12 || dayOfMonth < 1) return null
  const last = month === 2 && leap(year) ? 29 : (DAYS_IN[month - 1] ?? 31)
  return dayOfMonth > last ? null : { year, month, day: dayOfMonth }
}

/** Days since 1970-01-01 of the proleptic Gregorian calendar (Howard Hinnant's `days_from_civil`). */
const ordinalOf = (d: Day): number => {
  const year = d.month <= 2 ? d.year - 1 : d.year
  const era = Math.floor(year / 400)
  const yoe = year - era * 400
  const doy = Math.floor((153 * (d.month + (d.month > 2 ? -3 : 9)) + 2) / 5) + d.day - 1
  const doe = yoe * 365 + Math.floor(yoe / 4) - Math.floor(yoe / 100) + doy
  return era * 146_097 + doe - 719_468
}

/** `date.isoformat()`. */
export const iso = (d: Day): string =>
  `${String(d.year).padStart(4, "0")}-${String(d.month).padStart(2, "0")}-${String(d.day).padStart(2, "0")}`

/** The day an ISO label names, or none: only its first ten characters are read. */
export const parseDay = (label: string): Day | null => {
  const found = /^(\d{4})-(\d{2})-(\d{2})/.exec(label.slice(0, 10))
  return found === null ? null : day(Number(found[1]), Number(found[2]), Number(found[3]))
}

/** Days apart, `b − a`. */
export const daysBetween = (a: Day, b: Day): number => ordinalOf(b) - ordinalOf(a)

/** Whether `a` is on or after `b`. */
export const onOrAfter = (a: Day, b: Day): boolean => daysBetween(b, a) >= 0

/** An instant's day on the UTC calendar: `datetime.date()` of an aware UTC one. */
export const utcDay = (instant: DateTime.DateTime): Day => {
  const parts = DateTime.toPartsUtc(instant)
  return { year: parts.year, month: parts.month, day: parts.day }
}

/** Monday is 0, as `date.weekday()` counts. */
export const weekday = (d: Day): number => (((ordinalOf(d) + 3) % 7) + 7) % 7

/** '13 Sep' — the shortest form that still says which month. */
export const dayMonth = (d: Day): string => `${d.day} ${MONTHS[d.month - 1]}`

/** 'Sun 13 Sep'. */
export const weekdayDayMonth = (d: Day): string => `${WEEKDAYS[weekday(d)]} ${dayMonth(d)}`

/** 'Sat 29 Aug, 14:00', on the UTC clock: what FPL publishes and its own site shows. */
export const atTime = (instant: DateTime.DateTime): string => {
  const parts = DateTime.toPartsUtc(instant)
  const pad = (n: number) => String(n).padStart(2, "0")
  return `${weekdayDayMonth(utcDay(instant))}, ${pad(parts.hour)}:${pad(parts.minute)}`
}

/** '19-23 Nov', '30 Nov - 6 Dec', or one day. */
export const span = (first: Day, last: Day): string => {
  if (daysBetween(first, last) === 0) return dayMonth(first)
  if (first.month === last.month) return `${first.day}-${dayMonth(last)}`
  return `${dayMonth(first)} - ${dayMonth(last)}`
}
