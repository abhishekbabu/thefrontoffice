import { DateTime, Effect, Option, Schema, SchemaGetter, SchemaIssue } from "effect"

/**
 * Reading and writing the timestamps platforms publish and the caches keep:
 * `platforms/timestamps.py`, plus the two spellings Python's `datetime`
 * writes. The one module allowed the `Date` global (`.oxlintrc.json`); every
 * other module reads time through `Clock`/`DateTime`, so a test sets it.
 *
 * Platforms disagree about offsets: FPL and ESPN stamp UTC with a trailing
 * `Z`, others send none and mean UTC by it. Each comes out an aware UTC
 * instant, comparable with every other and with `DateTime.now`.
 */

/** The league schedules by Pacific time, so basketball's day boundary is Pacific's, never the machine's. */
export const PACIFIC = DateTime.zoneMakeNamedUnsafe("America/Los_Angeles")

/** A timestamp Python's `datetime.fromisoformat` reads: a date, a time to the microsecond, an optional offset. */
const ISO =
  /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:[.,](\d{1,9}))?)?)?\s*(Z|[+-]\d{2}(?::?\d{2}(?::?\d{2}(?:\.\d{1,6})?)?)?)?$/i

/** A text this module cannot place on a timeline. */
export class TimestampError extends Schema.TaggedError<TimestampError>()("TimestampError", { text: Schema.String }) {
  override get message(): string {
    return `Not an ISO-8601 timestamp: ${JSON.stringify(this.text)}`
  }
}

/** Seconds east of UTC an offset names: `Z`, `+05:30`, `-0800`, `+00:00:00`. */
const offsetSeconds = (offset: string): number => {
  if (offset.toUpperCase() === "Z") return 0
  const sign = offset.startsWith("-") ? -1 : 1
  const digits = offset.slice(1).replaceAll(":", "")
  const [hours, minutes, seconds] = [digits.slice(0, 2), digits.slice(2, 4), digits.slice(4, 6)].map((part) => Number(part || "0"))
  return sign * ((hours ?? 0) * 3600 + (minutes ?? 0) * 60 + (seconds ?? 0))
}

/** The instant `text` names, in epoch milliseconds; none where it names no real instant (a 31st of April). */
const epochMillis = (text: string): Option.Option<number> => {
  const found = ISO.exec(text.trim())
  if (found === null) return Option.none()
  const [, y, mo, d, h = "0", mi = "0", s = "0", fraction = "", offset] = found
  const [year, month, day, hour, minute, second] = [y, mo, d, h, mi, s].map(Number) as [number, number, number, number, number, number]
  const millis = Number(fraction.padEnd(3, "0").slice(0, 3))
  // Date.UTC rolls an out-of-range field over; Python refuses one, but for 24:00, the next day's midnight.
  const midnight = hour === 24 && minute === 0 && second === 0 && Number(fraction || "0") === 0
  const date = new Date(Date.UTC(year, month - 1, day))
  const real =
    date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day && (hour < 24 || midnight) && minute < 60 && second < 60
  const local = Date.UTC(year, month - 1, day, hour, minute, second, millis)
  if (!real) return Option.none()
  return Option.some(local - (offset === undefined ? 0 : offsetSeconds(offset)) * 1000)
}

/**
 * `text` as an aware UTC instant: `parse_utc`. A naive timestamp is taken to
 * be UTC, which is what every platform here means by one without an offset.
 */
export const parseUtc = (text: string): Effect.Effect<DateTime.Utc, TimestampError> =>
  Option.match(epochMillis(text), {
    onNone: () => Effect.fail(new TimestampError({ text })),
    onSome: (millis) => Effect.succeed(DateTime.makeUnsafe(millis)),
  })

/**
 * `text` as an instant only where it carries its own offset: what the cache's
 * `_instant` accepts, since a stored time without one cannot be placed.
 */
export const parseAware = (text: string): Option.Option<DateTime.Utc> =>
  /(Z|[+-]\d{2}(:?\d{2}(:?\d{2}(\.\d{1,6})?)?)?)$/i.test(text.trim()) ? Option.map(epochMillis(text), DateTime.makeUnsafe) : Option.none()

/**
 * An instant as Python's `datetime.isoformat()` writes an aware UTC one:
 * microseconds, which `DateTime` holds to the millisecond, left off where
 * they are nought, and the offset as `+00:00`.
 */
export const formatPython = (instant: DateTime.DateTime): string => {
  const iso = DateTime.formatIso(DateTime.toUtc(instant))
  const [seconds = iso, fraction = "000Z"] = iso.split(".")
  const millis = fraction.slice(0, 3)
  return millis === "000" ? `${seconds}+00:00` : `${seconds}.${millis}000+00:00`
}

/**
 * An instant as the wire carries it, as Pydantic's `model_dump(mode="json")`
 * writes an aware UTC datetime: microseconds where there are any, and `Z`.
 */
export const formatWire = (instant: DateTime.DateTime): string => {
  const iso = DateTime.formatIso(DateTime.toUtc(instant))
  const [seconds = iso, fraction = "000Z"] = iso.split(".")
  const millis = fraction.slice(0, 3)
  return millis === "000" ? `${seconds}Z` : `${seconds}.${millis}000Z`
}

/**
 * A platform's timestamp text as the wire carries the instant it names, to
 * the microsecond Python keeps (`DateTime` holds milliseconds): `formatWire`
 * of the instant, its sub-millisecond digits put back. None where it names no instant.
 */
export const wireOf = (text: string): Option.Option<string> =>
  Option.map(epochMillis(text), (millis) => {
    const fraction = (ISO.exec(text.trim())?.[7] ?? "").padEnd(6, "0").slice(0, 6)
    const [seconds = ""] = DateTime.formatIso(DateTime.makeUnsafe(millis)).split(".")
    return fraction === "000000" ? `${seconds}Z` : `${seconds}.${fraction}Z`
  })

/** A date as `date.isoformat()` writes it, on the calendar of `zone`: `YYYY-MM-DD`. */
export const isoDate = (instant: DateTime.DateTime, zone: DateTime.TimeZone = PACIFIC): string =>
  DateTime.formatIsoDate(DateTime.setZone(instant, zone))

/** Today's date on `zone`'s calendar, Pacific's unless told: what basketball's day boundary reads. */
export const today = (zone: DateTime.TimeZone = PACIFIC): Effect.Effect<string> =>
  Effect.map(DateTime.now, (now) => isoDate(now, zone))

/**
 * A platform's timestamp text, decoded as an aware UTC instant and encoded as
 * Python writes one: the field type for an instant a platform published or a
 * store kept.
 */
export const UtcFromString = Schema.String.pipe(
  Schema.decodeTo(Schema.DateTimeUtc, {
    decode: SchemaGetter.transformEffect((text: string) =>
      Option.match(epochMillis(text), {
        onNone: () => Effect.fail(new SchemaIssue.InvalidValue({ message: "not an ISO-8601 timestamp" }, text)),
        onSome: (millis) => Effect.succeed(DateTime.makeUnsafe(millis)),
      }),
    ),
    encode: SchemaGetter.transform(formatPython),
  }),
)

/** An HTTP date (`Wed, 21 Oct 2015 07:28:00 GMT`), as a `Retry-After` header may name one; nothing where it is not one. */
export const parseHttpDate = (text: string): Option.Option<DateTime.Utc> => {
  if (!/^[A-Za-z]{3}, \d{1,2} [A-Za-z]{3} \d{4} \d{2}:\d{2}:\d{2} (GMT|UTC|[+-]\d{4})$/.test(text.trim())) return Option.none()
  const millis = Date.parse(text)
  return Number.isNaN(millis) ? Option.none() : Option.some(DateTime.makeUnsafe(millis))
}
