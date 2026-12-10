/**
 * Python's arithmetic and formatting, where JavaScript's differs: what a port
 * needs so a figure reads the same from either server.
 *
 * - `sum` of floats is compensated in CPython (3.12+, Neumaier); a plain loop
 *   drifts in the last bits.
 * - `round` and the `f` format round half to even on the double's exact value;
 *   `toFixed` rounds a tie up (`(0.25).toFixed(1)` is "0.3", Python says "0.2").
 * - strings order by code point; `<` orders by UTF-16 unit.
 */

/** `sum(values)` as CPython adds floats: Neumaier's compensated sum, the compensation added once at the end. */
export const sum = (values: Iterable<number>): number => {
  let total = 0
  let compensation = 0
  for (const x of values) {
    const t = total + x
    compensation += Math.abs(total) >= Math.abs(x) ? total - t + x : x - t + total
    total = t
  }
  return compensation !== 0 && Number.isFinite(compensation) ? total + compensation : total
}

/** `sum(values) / len(values)`, as a plain mean is written; NaN for none. */
export const mean = (values: ReadonlyArray<number>): number => sum(values) / values.length

/** The digits of `|x|` rounded half to even at `digits` places, as `[integer, fraction]`. */
const roundedDigits = (abs: number, digits: number): readonly [string, string] => {
  // Far enough past the kept digits to tell a tie from a near one: a double's
  // expansion differs from an exact half by at least an ulp, which shows well
  // within thirty digits at any magnitude a figure here has.
  const wide = abs.toFixed(Math.min(100, digits + 30))
  const [whole = "0", fraction = ""] = wide.split(".")
  const kept = fraction.slice(0, digits)
  const rest = fraction.slice(digits)
  const last = Number((whole + kept).slice(-1))
  const up = rest[0] === undefined ? false : rest[0] > "5" || (rest[0] === "5" && (/[1-9]/.test(rest.slice(1)) || last % 2 === 1))
  const scaled = BigInt(whole + kept) + (up ? 1n : 0n)
  const text = scaled.toString().padStart(digits + 1, "0")
  return [text.slice(0, text.length - digits), text.slice(text.length - digits)]
}

/** `round(x, digits)`: half to even on the exact value, as CPython rounds; `round(x)` with no digits. */
export const round = (x: number, digits = 0): number => {
  if (!Number.isFinite(x) || x === 0 || Math.abs(x) >= 1e21) return x
  const [whole, fraction] = roundedDigits(Math.abs(x), digits)
  const value = Number(fraction === "" ? whole : `${whole}.${fraction}`)
  return x < 0 ? -value : value
}

/** `f"{x:.{digits}f}"`: fixed point, half to even, a negative that rounds to nought still signed ("-0.0"). */
export const fixed = (x: number, digits: number): string => {
  if (Number.isNaN(x)) return "nan"
  if (!Number.isFinite(x)) return x > 0 ? "inf" : "-inf"
  const [whole, fraction] = roundedDigits(Math.abs(x), digits)
  const sign = x < 0 || Object.is(x, -0) ? "-" : ""
  return `${sign}${whole}${digits > 0 ? `.${fraction}` : ""}`
}

/** `f"{x:.{digits}%}"`: a share as a percentage, multiplied as Python multiplies it. */
export const percent = (x: number, digits = 0): string => `${fixed(x * 100, digits)}%`

/** `f"{n:,}"` for a whole number: thousands separated by commas. */
export const grouped = (n: number): string => {
  const digits = Math.abs(Math.trunc(n)).toString()
  return `${n < 0 ? "-" : ""}${digits.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}`
}

/** `str(n)` of a whole number, never JavaScript's exponent form. */
export const int = (n: number): string => BigInt(Math.trunc(n)).toString()

/**
 * `s.casefold()` for the text a name or a club is: lower case, with the
 * folds `toLowerCase` does not make.
 */
export const casefold = (s: string): string => s.toLowerCase().replaceAll("ß", "ss").replaceAll("ς", "σ")

/** Python's `<` on strings: by code point, where JavaScript's orders a surrogate pair before U+E000–U+FFFF. */
export const compareText = (a: string, b: string): number => {
  const left = Array.from(a, (char) => char.codePointAt(0) ?? 0)
  const right = Array.from(b, (char) => char.codePointAt(0) ?? 0)
  for (let i = 0; i < Math.min(left.length, right.length); i++) {
    const gap = (left[i] ?? 0) - (right[i] ?? 0)
    if (gap !== 0) return gap
  }
  return left.length - right.length
}

/** One part of a sort key: a number, a string, or a flag (False before True, as Python orders them). */
export type Key = number | string | boolean

/** Python's tuple comparison over keys of the same shape. */
export const compareKeys = (a: ReadonlyArray<Key>, b: ReadonlyArray<Key>): number => {
  for (let i = 0; i < Math.min(a.length, b.length); i++) {
    const left = a[i]
    const right = b[i]
    if (typeof left === "string" && typeof right === "string") {
      const gap = compareText(left, right)
      if (gap !== 0) return gap
      continue
    }
    const gap = Number(left) - Number(right)
    if (gap !== 0) return gap
  }
  return a.length - b.length
}

/**
 * `sorted(items, key=key, reverse=reverse)`: stable, ties kept in their
 * order either way (Python's reverse sort keeps equal items as they came).
 */
export const sorted = <A>(items: Iterable<A>, key: (item: A) => ReadonlyArray<Key> | Key, reverse = false): Array<A> => {
  const keyed = Array.from(items, (item) => {
    const found = key(item)
    return { item, key: Array.isArray(found) ? (found as ReadonlyArray<Key>) : [found as Key] }
  })
  keyed.sort((a, b) => (reverse ? compareKeys(b.key, a.key) : compareKeys(a.key, b.key)))
  return keyed.map(({ item }) => item)
}

/** `max(items, key=key)`: the first of the largest; undefined for none. */
export const maxBy = <A>(items: Iterable<A>, key: (item: A) => ReadonlyArray<Key> | Key): A | undefined => {
  let best: { item: A; key: ReadonlyArray<Key> } | undefined
  for (const item of items) {
    const found = key(item)
    const k = Array.isArray(found) ? (found as ReadonlyArray<Key>) : [found as Key]
    if (best === undefined || compareKeys(k, best.key) > 0) best = { item, key: k }
  }
  return best?.item
}

/** `min(items, key=key)`: the first of the smallest; undefined for none. */
export const minBy = <A>(items: Iterable<A>, key: (item: A) => ReadonlyArray<Key> | Key): A | undefined => {
  let best: { item: A; key: ReadonlyArray<Key> } | undefined
  for (const item of items) {
    const found = key(item)
    const k = Array.isArray(found) ? (found as ReadonlyArray<Key>) : [found as Key]
    if (best === undefined || compareKeys(k, best.key) < 0) best = { item, key: k }
  }
  return best?.item
}
