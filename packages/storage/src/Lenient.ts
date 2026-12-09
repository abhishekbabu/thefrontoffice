import { Schema, SchemaGetter } from "effect"

/**
 * Text as the Python stores read it back, `str(value)`: a string, or a number
 * an older entry kept in its place. Written back as text.
 */
export const Text = Schema.Union([Schema.String, Schema.Number]).pipe(
  Schema.decodeTo(Schema.String, {
    decode: SchemaGetter.transform((value: string | number) => String(value)),
    encode: SchemaGetter.transform((value: string) => value),
  }),
)

/** A date as `date.isoformat()` writes it, the label a day's entry is kept under: `YYYY-MM-DD`. */
export const IsoDate = Schema.String.check(Schema.isPattern(/^\d{4}-\d{2}-\d{2}$/))
