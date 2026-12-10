import { Option } from "effect"

/**
 * Two answers to the same request compared as data, the migration's one
 * rule for "the same" (plan §3.2): JSON values, object keys in any order,
 * numbers equal within a relative `tolerance` (libm and summation drift in
 * the last bits), everything else exact. What the goldens replay and the
 * gateway's shadow mode both read.
 */

/** Where two answers part: the JSON path, and what each side holds there. */
export interface Difference {
  readonly path: string
  readonly left: unknown
  readonly right: unknown
}

/** Relative tolerance on numbers: 1e-9, well above an ulp and well below any figure a page shows. */
export const TOLERANCE = 1e-9

const isObject = (value: unknown): value is Readonly<Record<string, unknown>> =>
  typeof value === "object" && value !== null && !Array.isArray(value)

const close = (a: number, b: number, tolerance: number) =>
  a === b || Math.abs(a - b) <= tolerance * Math.max(Math.abs(a), Math.abs(b))

const step = (path: string, key: string | number) =>
  typeof key === "number" ? `${path}[${key}]` : /^[A-Za-z_][A-Za-z0-9_]*$/.test(key) ? `${path}.${key}` : `${path}[${JSON.stringify(key)}]`

/** The first place `left` and `right` differ, depth first; none where they are the same answer. */
export const firstDifference = (left: unknown, right: unknown, path = "$", tolerance = TOLERANCE): Option.Option<Difference> => {
  const differ = Option.some({ path, left, right })
  if (typeof left === "number" && typeof right === "number") return close(left, right, tolerance) ? Option.none() : differ
  if (Array.isArray(left) && Array.isArray(right)) {
    for (let i = 0; i < Math.min(left.length, right.length); i++) {
      const found = firstDifference(left[i], right[i], step(path, i), tolerance)
      if (Option.isSome(found)) return found
    }
    return left.length === right.length ? Option.none() : Option.some({ path: `${path}.length`, left: left.length, right: right.length })
  }
  if (isObject(left) && isObject(right)) {
    const keys = [...new Set([...Object.keys(left), ...Object.keys(right)])].sort()
    for (const key of keys) {
      if (!(key in left) || !(key in right)) return Option.some({ path: step(path, key), left: left[key], right: right[key] })
      const found = firstDifference(left[key], right[key], step(path, key), tolerance)
      if (Option.isSome(found)) return found
    }
    return Option.none()
  }
  return left === right ? Option.none() : differ
}
