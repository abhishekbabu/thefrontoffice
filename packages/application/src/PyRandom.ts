import { sha512 } from "./Sha512"

/**
 * CPython's `random.Random`, draw for draw: the Mersenne Twister (MT19937) it
 * runs, seeded the way `Random(seed)` seeds it, and the methods the engines
 * call. A forecast seeded `f"{seed}:{group}"` in Python and here rolls the same
 * dice, so a ported engine answers with the same chances.
 *
 * Effect's `Random` is a different generator: switching to it would move every
 * seeded answer, which is a decision to take on purpose, not by porting.
 *
 * Follows `Modules/_randommodule.c` and `Lib/random.py` (3.15).
 */

const N = 624
const M = 397
const MATRIX_A = 0x9908b0df
const UPPER = 0x80000000
const LOWER = 0x7fffffff
/** `TWOPI` in random.py: one constant, so `random() * TWOPI` rounds once, as there. */
const TWOPI = 2 * Math.PI

/** A seed as Python accepts one here: an int (all its bits are used) or a str (version 2, through SHA-512). */
export type Seed = number | bigint | string

/** A seed's integer: a str's UTF-8 bytes and their SHA-512 digest, read as one big-endian number. */
const integerOf = (seed: Seed): bigint => {
  if (typeof seed === "string") {
    const bytes = new TextEncoder().encode(seed)
    const joined = new Uint8Array([...bytes, ...sha512(bytes)])
    return joined.reduce((n, byte) => (n << 8n) | BigInt(byte), 0n)
  }
  if (typeof seed === "number" && !Number.isSafeInteger(seed)) {
    throw new RangeError(`PyRandom takes an integer or a string seed, not ${seed}.`)
  }
  return BigInt(seed)
}

/** The seed's absolute value as 32-bit words, least significant first: `random_seed` in C. */
const keyOf = (seed: Seed): Array<number> => {
  let n = integerOf(seed)
  n = n < 0n ? -n : n
  const key: Array<number> = []
  do {
    key.push(Number(n & 0xffffffffn))
    n >>= 32n
  } while (n > 0n)
  return key
}

/** Where `x` would go in the sorted `a` after any equal to it: `bisect.bisect_right(a, x, 0, hi)`. */
const bisectRight = (a: ReadonlyArray<number>, x: number, hi: number): number => {
  let lo = 0
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (x < a[mid]!) hi = mid
    else lo = mid + 1
  }
  return lo
}

export interface ChoicesOptions {
  readonly weights?: ReadonlyArray<number> | undefined
  readonly cumWeights?: ReadonlyArray<number> | undefined
  readonly k?: number | undefined
}

export class PyRandom {
  private readonly mt = new Uint32Array(N)
  private index = N + 1
  /** The second of the last pair `gauss` drew, which its next call returns: `gauss_next`. */
  private gaussNext: number | undefined

  constructor(seed: Seed) {
    this.initByArray(keyOf(seed))
  }

  private initGenrand(s: number): void {
    const mt = this.mt
    mt[0] = s >>> 0
    for (let i = 1; i < N; i++) {
      const prev = mt[i - 1]!
      mt[i] = Math.imul(1812433253, prev ^ (prev >>> 30)) + i
    }
    this.index = N
  }

  private initByArray(key: ReadonlyArray<number>): void {
    const mt = this.mt
    this.initGenrand(19650218)
    let i = 1
    let j = 0
    const at = (n: number) => mt[n]!
    for (let k = Math.max(N, key.length); k > 0; k--) {
      const prev = at(i - 1)
      mt[i] = (at(i) ^ Math.imul(prev ^ (prev >>> 30), 1664525)) + key[j]! + j
      i++
      j++
      if (i >= N) {
        mt[0] = at(N - 1)
        i = 1
      }
      if (j >= key.length) j = 0
    }
    for (let k = N - 1; k > 0; k--) {
      const prev = at(i - 1)
      mt[i] = (at(i) ^ Math.imul(prev ^ (prev >>> 30), 1566083941)) - i
      i++
      if (i >= N) {
        mt[0] = at(N - 1)
        i = 1
      }
    }
    mt[0] = 0x80000000
  }

  /** The next 32 random bits: `genrand_uint32`. */
  private next32(): number {
    const mt = this.mt
    const at = (n: number) => mt[n]!
    if (this.index >= N) {
      for (let kk = 0; kk < N; kk++) {
        const y = (at(kk) & UPPER) | (at((kk + 1) % N) & LOWER)
        mt[kk] = at((kk + M) % N) ^ (y >>> 1) ^ (y & 1 ? MATRIX_A : 0)
      }
      this.index = 0
    }
    let y = at(this.index++)
    y ^= y >>> 11
    y ^= (y << 7) & 0x9d2c5680
    y ^= (y << 15) & 0xefc60000
    y ^= y >>> 18
    return y >>> 0
  }

  /** A float in [0, 1) with 53 random bits: `random()`. */
  random(): number {
    const a = this.next32() >>> 5
    const b = this.next32() >>> 6
    return (a * 67108864 + b) / 9007199254740992
  }

  /** `k` random bits as a non-negative integer: `getrandbits(k)`. */
  getrandbits(k: number): bigint {
    if (!Number.isInteger(k) || k < 0) throw new RangeError("number of bits must be non-negative")
    if (k === 0) return 0n
    if (k <= 32) return BigInt(this.next32() >>> (32 - k))
    let result = 0n
    let shift = 0n
    for (let left = k; left > 0; left -= 32, shift += 32n) {
      const bits = left < 32 ? this.next32() >>> (32 - left) : this.next32()
      result |= BigInt(bits) << shift
    }
    return result
  }

  /** An integer in [0, n), drawn the way every choice is: `_randbelow_with_getrandbits`. */
  randbelow(n: number): number {
    const k = n.toString(2).length
    if (k <= 32) {
      let r = this.next32() >>> (32 - k)
      while (r >= n) r = this.next32() >>> (32 - k)
      return r
    }
    const limit = BigInt(n)
    let r = this.getrandbits(k)
    while (r >= limit) r = this.getrandbits(k)
    return Number(r)
  }

  /** One element of `items`: `choice(seq)`. */
  choice<A>(items: ReadonlyArray<A>): A {
    if (items.length === 0) throw new RangeError("Cannot choose from an empty sequence")
    return items[this.randbelow(items.length)] as A
  }

  /** `k` elements drawn with replacement, by weight if given: `choices(population, weights, cum_weights=, k=)`. */
  choices<A>(population: ReadonlyArray<A>, options: ChoicesOptions = {}): Array<A> {
    const { weights, cumWeights, k = 1 } = options
    const n = population.length
    const drawn: Array<A> = []
    if (weights !== undefined && cumWeights !== undefined) {
      throw new TypeError("Cannot specify both weights and cumulative weights")
    }
    let total = 0
    // `accumulate(weights)`: summed left to right, as Python adds them.
    const cumulative = weights?.map((weight) => (total += weight)) ?? cumWeights
    if (cumulative === undefined) {
      for (let i = 0; i < k; i++) drawn.push(population[Math.floor(this.random() * n)] as A)
      return drawn
    }
    if (cumulative.length !== n) throw new RangeError("The number of weights does not match the population")
    total = cumulative[n - 1]!
    if (total <= 0) throw new RangeError("Total of weights must be greater than zero")
    if (!Number.isFinite(total)) throw new RangeError("Total of weights must be finite")
    for (let i = 0; i < k; i++) drawn.push(population[bisectRight(cumulative, this.random() * total, n - 1)] as A)
    return drawn
  }

  /** A normal draw, two at a time by Box–Muller, the second kept for the next call: `gauss(mu, sigma)`. */
  gauss(mu = 0, sigma = 1): number {
    let z = this.gaussNext
    this.gaussNext = undefined
    if (z === undefined) {
      const x2pi = this.random() * TWOPI
      const g2rad = Math.sqrt(-2 * Math.log(1 - this.random()))
      z = Math.cos(x2pi) * g2rad
      this.gaussNext = Math.sin(x2pi) * g2rad
    }
    return mu + z * sigma
  }

  /** `items` shuffled in place, Fisher–Yates from the end: `shuffle(x)`. */
  shuffle<A>(items: Array<A>): void {
    for (let i = items.length - 1; i > 0; i--) {
      const j = this.randbelow(i + 1)
      const held = items[i] as A
      items[i] = items[j] as A
      items[j] = held
    }
  }
}
