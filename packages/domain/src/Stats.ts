/**
 * CPython's `math.fsum` and the `statistics` functions the engines read,
 * computed as CPython computes them so a figure is the same from either
 * server: `fsum` exactly rounded (Shewchuk's partials, then the half-way
 * correction), `fmean` over it, and `pvariance`/`pstdev` from the exact sum
 * of squares, rounded once at the end.
 */

/** `math.fsum(values)`: the correctly rounded sum, as CPython's `msum` keeps it in non-overlapping partials. */
export const fsum = (values: Iterable<number>): number => {
  const partials: Array<number> = []
  let special = 0
  for (let x of values) {
    if (!Number.isFinite(x)) {
      special += x
      continue
    }
    let i = 0
    for (let y of partials) {
      if (Math.abs(x) < Math.abs(y)) [x, y] = [y, x]
      const hi = x + y
      const lo = y - (hi - x)
      if (lo !== 0) partials[i++] = lo
      x = hi
    }
    partials.length = i
    partials.push(x)
  }
  if (special !== 0 || Number.isNaN(special)) return special
  let n = partials.length
  if (n === 0) return 0
  let hi = partials[--n]!
  let lo = 0
  while (n > 0) {
    const x = hi
    const y = partials[--n]!
    hi = x + y
    lo = y - (hi - x)
    if (lo !== 0) break
  }
  // A sum exactly half-way between two doubles rounds as the partials below it say.
  if (n > 0 && ((lo < 0 && partials[n - 1]! < 0) || (lo > 0 && partials[n - 1]! > 0))) {
    const y = lo * 2
    const x = hi + y
    if (y === x - hi) hi = x
  }
  return hi
}

/** `statistics.fmean(values)`: `fsum` over the count. Refused for none, as Python raises. */
export const fmean = (values: ReadonlyArray<number>): number => {
  if (values.length === 0) throw new RangeError("fmean requires at least one data point")
  return fsum(values) / values.length
}

/** `statistics.median(values)`: the middle one, or the mean of the middle two. Refused for none. */
export const median = (values: Iterable<number>): number => {
  const ordered = [...values].sort((a, b) => a - b)
  const n = ordered.length
  if (n === 0) throw new RangeError("no median for empty data")
  const half = Math.floor(n / 2)
  return n % 2 === 1 ? ordered[half]! : (ordered[half - 1]! + ordered[half]!) / 2
}

// ── exact fractions, for the variance ─────────────────────────────────────

/** A double as the exact fraction it is: `numerator / 2^shift`. */
const exact = (x: number): { readonly numerator: bigint; readonly shift: bigint } => {
  const view = new DataView(new ArrayBuffer(8))
  view.setFloat64(0, x)
  const bits = view.getBigUint64(0)
  const negative = bits >> 63n === 1n
  const exponent = Number((bits >> 52n) & 0x7ffn)
  const fraction = bits & ((1n << 52n) - 1n)
  const mantissa = exponent === 0 ? fraction : fraction | (1n << 52n)
  const shift = BigInt(1075 - (exponent === 0 ? 1 : exponent))
  return { numerator: negative ? -mantissa : mantissa, shift }
}

/** The bits in `n` (positive): `int.bit_length`. */
const bitLength = (n: bigint): number => n.toString(2).length

/** `n / d` (d > 0) correctly rounded to a double: `int / int` in Python. */
export const ratio = (n: bigint, d: bigint): number => {
  if (n === 0n) return 0
  const negative = n < 0n
  const top = negative ? -n : n
  // Enough quotient bits that a sticky bit below them rounds as the whole remainder would.
  const scale = BigInt(Math.max(0, 66 - (bitLength(top) - bitLength(d))))
  const scaled = top << scale
  const q = scaled / d
  const sticky = q * d === scaled ? 0n : 1n
  const value = Number((q << 1n) | sticky) * 2 ** -Number(scale + 1n)
  return negative ? -value : value
}

/** The exact sum of squared deviations from the mean, over the count: `statistics._ss` then `/ n`, as `num / den`. */
const meanSquare = (values: ReadonlyArray<number>): { readonly num: bigint; readonly den: bigint } => {
  const n = BigInt(values.length)
  const fractions = values.map(exact)
  const shift = fractions.reduce((most, f) => (f.shift > most ? f.shift : most), 0n)
  // Every value over one common denominator 2^shift.
  const scaled = fractions.map((f) => f.numerator << (shift - f.shift))
  const total = scaled.reduce((a, b) => a + b, 0n)
  // Σ(x - T/n)² = (Σ(n·x - T)²) / n², each x as scaled / 2^shift.
  const squares = scaled.reduce((acc, x) => acc + (n * x - total) ** 2n, 0n)
  return { num: squares, den: n * n * n * (1n << (2n * shift)) }
}

/** `statistics.pvariance(values)`: the population variance, exact until its one rounding. Refused for none. */
export const pvariance = (values: ReadonlyArray<number>): number => {
  if (values.length === 0) throw new RangeError("pvariance requires at least one data point")
  const { num, den } = meanSquare(values)
  return ratio(num, den)
}

/** ⌊√n⌋: `math.isqrt`. */
export const isqrt = (n: bigint): bigint => {
  if (n < 2n) return n
  let x = 1n << BigInt(Math.ceil(bitLength(n) / 2))
  for (;;) {
    const y = (x + n / x) >> 1n
    if (y >= x) return x
    x = y
  }
}

/** ⌊√(n/m)⌋ with its last bit set where inexact: `statistics._integer_sqrt_of_frac_rto`. */
const sqrtRoundToOdd = (n: bigint, m: bigint): bigint => {
  const a = isqrt(n / m)
  return a * a * m !== n ? a | 1n : a
}

/** Twice a double's precision and three bits more: `statistics._sqrt_bit_width`. */
const SQRT_BITS = 2 * 53 + 3

/** `statistics.pstdev(values)`: the correctly rounded square root of the exact population variance. */
export const pstdev = (values: ReadonlyArray<number>): number => {
  if (values.length === 0) throw new RangeError("pstdev requires at least one data point")
  const { num, den } = meanSquare(values)
  if (num === 0n) return 0
  const q = Math.floor((bitLength(num) - bitLength(den) - SQRT_BITS) / 2)
  return q >= 0
    ? ratio(sqrtRoundToOdd(num, den << BigInt(2 * q)) << BigInt(q), 1n)
    : ratio(sqrtRoundToOdd(num << BigInt(-2 * q), den), 1n << BigInt(-q))
}

/**
 * `NormalDist(mu, sigma).inv_cdf(p)`: Wichura's AS241, in CPython's order of
 * operations. Refused outside (0, 1), as Python raises.
 */
export const invCdf = (p: number, mu = 0, sigma = 1): number => {
  if (p <= 0 || p >= 1) throw new RangeError("p must be in the range 0.0 < p < 1.0")
  const q = p - 0.5
  if (Math.abs(q) <= 0.425) {
    const r = 0.180625 - q * q
    const num =
      (((((((2509.0809287301227 * r + 33430.57558358813) * r + 67265.7709270087) * r + 45921.95393154987) * r +
        13731.69376550946) *
        r +
        1971.5909503065513) *
        r +
        133.14166789178438) *
        r +
        3.3871328727963665) *
      q
    const den =
      ((((((5226.495278852854 * r + 28729.085735721943) * r + 39307.89580009271) * r + 21213.794301586597) * r +
        5394.196021424751) *
        r +
        687.1870074920579) *
        r +
        42.31333070160091) *
        r +
      1.0
    return mu + (num / den) * sigma
  }
  let r = Math.sqrt(-Math.log(q <= 0 ? p : 1 - p))
  let num: number
  let den: number
  if (r <= 5) {
    r = r - 1.6
    num =
      ((((((0.0007745450142783414 * r + 0.022723844989269184) * r + 0.2417807251774506) * r + 1.2704582524523684) * r +
        3.6478483247632045) *
        r +
        5.769497221460691) *
        r +
        4.630337846156546) *
        r +
      1.4234371107496835
    den =
      ((((((1.0507500716444169e-09 * r + 0.0005475938084995345) * r + 0.015198666563616457) * r + 0.14810397642748008) * r +
        0.6897673349851) *
        r +
        1.6763848301838038) *
        r +
        2.053191626637759) *
        r +
      1.0
  } else {
    r = r - 5
    num =
      ((((((2.0103343992922881e-07 * r + 2.7115555687434876e-05) * r + 0.0012426609473880784) * r + 0.026532189526576124) * r +
        0.29656057182850487) *
        r +
        1.7848265399172913) *
        r +
        5.463784911164114) *
        r +
      6.657904643501103
    den =
      ((((((2.0442631033899397e-15 * r + 1.421511758316446e-07) * r + 1.8463183175100548e-05) * r + 0.0007868691311456133) * r +
        0.014875361290850615) *
        r +
        0.1369298809227358) *
        r +
        0.599832206555888) *
        r +
      1.0
  }
  const x = num / den
  return mu + (q < 0 ? -x : x) * sigma
}
