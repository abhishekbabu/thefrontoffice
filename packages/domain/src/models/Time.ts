import { Schema } from "effect"

/**
 * An instant as the wire carries it: ISO 8601 with its offset, as Python's
 * `model_dump(mode="json")` writes an aware datetime. Kept as its text so a
 * body round-trips byte for byte while both servers answer.
 */
export const Instant = Schema.String.annotate({ format: "date-time" })

/** A calendar day as the wire carries it: `YYYY-MM-DD`, a label rather than an instant. */
export const IsoDate = Schema.String.annotate({ format: "date" })
