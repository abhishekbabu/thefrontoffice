/**
 * JSON as Python's `json.dumps(value)` writes it, with its defaults: `", "`
 * and `": "` between items, every character outside printable ASCII escaped
 * as `\uXXXX`, a float as `repr` spells it, and `NaN`/`Infinity` bare. The
 * cache compresses exactly these bytes, so a row this writes reads back in
 * Python as the row Python would have written.
 *
 * Where the two cannot agree: JavaScript has one number type, so a float
 * with no fraction (`3.0`) is written as the integer `3`, which Python reads
 * back as an `int`; and an object's integer-like keys come first in
 * JavaScript, so a dict whose keys Python ordered otherwise is written in
 * that order instead. Neither changes what the value means.
 */

/** Characters `json.dumps` writes as themselves inside a string: printable ASCII but `"` and `\`. */
const PLAIN = /^[\x20-\x21\x23-\x5b\x5d-\x7e]*$/

const SHORT: Readonly<Record<string, string>> = {
  '"': '\\"',
  "\\": "\\\\",
  "\n": "\\n",
  "\r": "\\r",
  "\t": "\\t",
  "\b": "\\b",
  "\f": "\\f",
}

/** A string as `json.dumps` quotes it with `ensure_ascii`: one `\uXXXX`, lower-case, per UTF-16 unit. */
export const string = (text: string): string => {
  if (PLAIN.test(text)) return `"${text}"`
  let out = '"'
  for (const unit of text) {
    for (let i = 0; i < unit.length; i++) {
      const char = unit[i] ?? ""
      const code = unit.charCodeAt(i)
      out += SHORT[char] ?? (code >= 0x20 && code < 0x7f ? char : `\\u${code.toString(16).padStart(4, "0")}`)
    }
  }
  return `${out}"`
}

/**
 * A number as Python spells it: an integer in full, a float as `repr` does —
 * the shortest digits that read back the same, in exponent form below 1e-4
 * or from 1e16, with at least two exponent digits.
 */
export const number = (value: number): string => {
  if (Number.isNaN(value)) return "NaN"
  if (!Number.isFinite(value)) return value > 0 ? "Infinity" : "-Infinity"
  // Past 2**53 a number has lost an int's precision, so it was a float: spelled as one, `1e+22`.
  if (Number.isSafeInteger(value)) return Object.is(value, -0) ? "-0.0" : String(value)
  const [mantissa = "", exponentText = "0"] = value.toExponential().split("e")
  const exponent = Number(exponentText)
  if (exponent < -4 || exponent >= 16) {
    const sign = exponent < 0 ? "-" : "+"
    return `${mantissa}e${sign}${String(Math.abs(exponent)).padStart(2, "0")}`
  }
  // In this range JavaScript's own spelling is positional with the same digits; a whole float gains Python's `.0`.
  const positional = String(value)
  return positional.includes(".") ? positional : `${positional}.0`
}

/** `value` as `json.dumps(value)` writes it. */
export const dumps = (value: unknown): string => {
  if (value === null || value === undefined) return "null"
  switch (typeof value) {
    case "boolean":
      return value ? "true" : "false"
    case "number":
      return number(value)
    case "string":
      return string(value)
    case "object":
      if (Array.isArray(value)) return `[${value.map(dumps).join(", ")}]`
      return `{${Object.entries(value)
        .filter(([, item]) => item !== undefined)
        .map(([key, item]) => `${string(key)}: ${dumps(item)}`)
        .join(", ")}}`
    default:
      throw new TypeError(`Object of type ${typeof value} is not JSON serializable`)
  }
}

/**
 * `text` parsed as `json.loads` reads it: standard JSON plus the bare `NaN`,
 * `Infinity` and `-Infinity` that `json.dumps` writes for floats that are not finite.
 */
export const loads = (text: string): unknown => {
  try {
    return JSON.parse(text)
  } catch (error) {
    if (!/NaN|Infinity/.test(text)) throw error
    // Replace the bare tokens outside strings with sentinels, then restore them.
    const marked = text.replace(/"(?:[^"\\]|\\.)*"|(-?Infinity|NaN)/g, (match, bare: string | undefined) =>
      bare === undefined ? match : `{"__python_float__":"${bare}"}`,
    )
    return JSON.parse(marked, (_key, item: unknown) => {
      if (item !== null && typeof item === "object" && "__python_float__" in item) {
        const bare = (item as Record<string, string>)["__python_float__"]
        return bare === "NaN" ? Number.NaN : bare === "Infinity" ? Number.POSITIVE_INFINITY : Number.NEGATIVE_INFINITY
      }
      return item
    })
  }
}
