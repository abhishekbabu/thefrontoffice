import { assert, describe, it } from "@effect/vitest"
import { Schema } from "effect"
import { readFileSync } from "node:fs"
import { PyRandom, type Seed } from "./PyRandom"

/** What CPython drew, recorded by `scripts/py_random_streams.py`; see it for how each stream was drawn. */
const Streams = Schema.Struct({
  seed: Schema.Union([Schema.Struct({ int: Schema.String }), Schema.Struct({ str: Schema.String })]),
  random: Schema.Array(Schema.Number),
  gauss: Schema.Array(Schema.Number),
  getrandbits: Schema.Array(Schema.Tuple([Schema.Number, Schema.String])),
  choice: Schema.Array(Schema.Tuple([Schema.String, Schema.Array(Schema.String)])),
  choices: Schema.Struct({
    plain: Schema.Array(Schema.String),
    weighted: Schema.Array(Schema.String),
    cumulative: Schema.Array(Schema.String),
  }),
  shuffle: Schema.Array(Schema.Number),
  interleaved: Schema.Array(Schema.Union([Schema.Number, Schema.String])),
})

const Fixture = Schema.Struct({
  python: Schema.String,
  population: Schema.Array(Schema.String),
  weights: Schema.Array(Schema.Number),
  seeds: Schema.Array(Streams),
})

const fixture = Schema.decodeUnknownSync(Fixture)(
  JSON.parse(readFileSync(new URL("./PyRandom.fixture.json", import.meta.url), "utf8")),
)

const seedOf = (streams: typeof Streams.Type): Seed => ("int" in streams.seed ? BigInt(streams.seed.int) : streams.seed.str)

const drawn = <A>(count: number, draw: (_: unknown, i: number) => A) => Array.from({ length: count }, draw)

/** How many doubles lie between `a` and `b`: 0 for the same value. */
const ulpsBetween = (a: number, b: number) => {
  const view = new DataView(new ArrayBuffer(16))
  view.setFloat64(0, a)
  view.setFloat64(8, b)
  const gap = view.getBigInt64(0) - view.getBigInt64(8)
  return Number(gap < 0n ? -gap : gap)
}

/**
 * `gauss` goes through `log`, `cos` and `sin`, which no standard makes
 * correctly rounded. CPython calls the platform's libm; V8 (Node, where these
 * tests run) its own fdlibm port, which lands a unit in the last place away on
 * about 1 in 20 inputs. Bun calls the platform's libm, and matches exactly.
 * The uniform draws underneath are exact, so the streams never fall out of step.
 */
const LIBM_ULPS = 4

const assertClose = (actual: ReadonlyArray<number | string>, expected: ReadonlyArray<number | string>) => {
  assert.strictEqual(actual.length, expected.length)
  actual.forEach((value, i) => {
    const want = expected[i]
    if (typeof value === "number" && typeof want === "number") {
      assert.isAtMost(ulpsBetween(value, want), LIBM_ULPS, `draw ${i}: ${value} against ${want}`)
    } else {
      assert.strictEqual(value, want, `draw ${i}`)
    }
  })
}

describe("PyRandom draws what CPython's random.Random does", () => {
  it("was recorded from both int and str seeds", () => {
    assert.isTrue(fixture.seeds.some((streams) => "int" in streams.seed))
    assert.isTrue(fixture.seeds.some((streams) => "str" in streams.seed))
  })

  for (const streams of fixture.seeds) {
    describe(`seed ${JSON.stringify(streams.seed)}`, () => {
      it("random()", () => {
        const rng = new PyRandom(seedOf(streams))
        assert.deepStrictEqual(drawn(streams.random.length, () => rng.random()), streams.random)
      })

      it("gauss(), its second draw kept for the next call", () => {
        const rng = new PyRandom(seedOf(streams))
        assertClose(drawn(streams.gauss.length, () => rng.gauss(1, 0.25)), streams.gauss)
      })

      it("getrandbits(k), across and within 32-bit words", () => {
        const rng = new PyRandom(seedOf(streams))
        assert.deepStrictEqual(
          streams.getrandbits.map(([k]) => [k, String(rng.getrandbits(k))]),
          streams.getrandbits.map(([k, bits]) => [k, bits]),
        )
      })

      it("choice(), through _randbelow", () => {
        const rng = new PyRandom(seedOf(streams))
        const population = (n: number) => ({ length: n, at: (i: number) => String(i) })
        assert.deepStrictEqual(
          streams.choice.map(([n]) => {
            const size = Number(n)
            const picks = drawn(20, () => population(size).at(rng.randbelow(size)))
            return [n, picks]
          }),
          streams.choice.map(([n, picks]) => [n, picks]),
        )
      })

      it("choices(), unweighted, weighted and by cumulative weight", () => {
        const { population, weights } = fixture
        let sum = 0
        const cumWeights = weights.map((weight) => (sum += weight))
        assert.deepStrictEqual(
          {
            plain: new PyRandom(seedOf(streams)).choices(population, { k: 50 }),
            weighted: new PyRandom(seedOf(streams)).choices(population, { weights, k: 50 }),
            cumulative: new PyRandom(seedOf(streams)).choices(population, { cumWeights, k: 50 }),
          },
          streams.choices,
        )
      })

      it("shuffle()", () => {
        const items = drawn(20, (_, i) => i)
        new PyRandom(seedOf(streams)).shuffle(items)
        assert.deepStrictEqual(items, streams.shuffle)
      })

      it("every method on one generator, in turn", () => {
        const rng = new PyRandom(seedOf(streams))
        const mixed = [
          rng.gauss(),
          rng.random(),
          rng.gauss(),
          rng.choice([0, 1, 2, 3, 4, 5, 6]),
          rng.gauss(2, 3),
          rng.gauss(2, 3),
          String(rng.getrandbits(40)),
          rng.gauss(),
        ]
        assertClose(mixed, streams.interleaved)
      })
    })
  }
})

describe("PyRandom refuses what Python refuses", () => {
  const rng = new PyRandom(1)

  it("a seed that is neither an integer nor a string", () => {
    assert.throws(() => new PyRandom(1.5), RangeError)
  })

  it("a choice from nothing, and a negative number of bits", () => {
    assert.throws(() => rng.choice([]), RangeError)
    assert.throws(() => rng.getrandbits(-1), RangeError)
    assert.strictEqual(rng.getrandbits(0), 0n)
  })

  it("weights that cannot be drawn from", () => {
    assert.throws(() => rng.choices(["a"], { weights: [1], cumWeights: [1] }), TypeError)
    assert.throws(() => rng.choices(["a", "b"], { weights: [1] }), RangeError)
    assert.throws(() => rng.choices(["a"], { weights: [0] }), RangeError)
    assert.throws(() => rng.choices(["a"], { weights: [Number.POSITIVE_INFINITY] }), RangeError)
  })
})
