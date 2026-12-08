/**
 * SHA-512 (FIPS 180-4), synchronous and without a platform API, for the one
 * place a digest feeds arithmetic: seeding `PyRandom` from a string the way
 * CPython does. Not for anything secret; it is neither constant-time nor fast.
 */

const MASK = (1n << 64n) - 1n

const K = [
  "428a2f98d728ae22", "7137449123ef65cd", "b5c0fbcfec4d3b2f", "e9b5dba58189dbbc", "3956c25bf348b538",
  "59f111f1b605d019", "923f82a4af194f9b", "ab1c5ed5da6d8118", "d807aa98a3030242", "12835b0145706fbe",
  "243185be4ee4b28c", "550c7dc3d5ffb4e2", "72be5d74f27b896f", "80deb1fe3b1696b1", "9bdc06a725c71235",
  "c19bf174cf692694", "e49b69c19ef14ad2", "efbe4786384f25e3", "0fc19dc68b8cd5b5", "240ca1cc77ac9c65",
  "2de92c6f592b0275", "4a7484aa6ea6e483", "5cb0a9dcbd41fbd4", "76f988da831153b5", "983e5152ee66dfab",
  "a831c66d2db43210", "b00327c898fb213f", "bf597fc7beef0ee4", "c6e00bf33da88fc2", "d5a79147930aa725",
  "06ca6351e003826f", "142929670a0e6e70", "27b70a8546d22ffc", "2e1b21385c26c926", "4d2c6dfc5ac42aed",
  "53380d139d95b3df", "650a73548baf63de", "766a0abb3c77b2a8", "81c2c92e47edaee6", "92722c851482353b",
  "a2bfe8a14cf10364", "a81a664bbc423001", "c24b8b70d0f89791", "c76c51a30654be30", "d192e819d6ef5218",
  "d69906245565a910", "f40e35855771202a", "106aa07032bbd1b8", "19a4c116b8d2d0c8", "1e376c085141ab53",
  "2748774cdf8eeb99", "34b0bcb5e19b48a8", "391c0cb3c5c95a63", "4ed8aa4ae3418acb", "5b9cca4f7763e373",
  "682e6ff3d6b2b8a3", "748f82ee5defb2fc", "78a5636f43172f60", "84c87814a1f0ab72", "8cc702081a6439ec",
  "90befffa23631e28", "a4506cebde82bde9", "bef9a3f7b2c67915", "c67178f2e372532b", "ca273eceea26619c",
  "d186b8c721c0c207", "eada7dd6cde0eb1e", "f57d4f7fee6ed178", "06f067aa72176fba", "0a637dc5a2c898a6",
  "113f9804bef90dae", "1b710b35131c471b", "28db77f523047d84", "32caab7b40c72493", "3c9ebe0a15c9bebc",
  "431d67c49c100d4c", "4cc5d4becb3e42b6", "597f299cfc657e2a", "5fcb6fab3ad6faec", "6c44198c4a475817",
].map((hex) => BigInt(`0x${hex}`))

const INITIAL = [
  "6a09e667f3bcc908", "bb67ae8584caa73b", "3c6ef372fe94f82b", "a54ff53a5f1d36f1",
  "510e527fade682d1", "9b05688c2b3e6c1f", "1f83d9abfb41bd6b", "5be0cd19137e2179",
].map((hex) => BigInt(`0x${hex}`))

const rotr = (x: bigint, n: bigint) => ((x >> n) | (x << (64n - n))) & MASK

// In bounds by construction: every index below is under the array's fixed length.
const word = (words: ReadonlyArray<bigint>, i: number) => words[i]!

/** The message padded to a multiple of 128 bytes, its bit length in the last 16. */
const padded = (message: Uint8Array): Uint8Array => {
  const length = Math.ceil((message.length + 17) / 128) * 128
  const block = new Uint8Array(length)
  block.set(message)
  block[message.length] = 0x80
  let bits = BigInt(message.length) * 8n
  for (let i = length - 1; bits > 0n; i--, bits >>= 8n) block[i] = Number(bits & 0xffn)
  return block
}

export const sha512 = (message: Uint8Array): Uint8Array => {
  const hash = [...INITIAL]
  const block = padded(message)
  for (let offset = 0; offset < block.length; offset += 128) {
    const w: Array<bigint> = []
    for (let i = 0; i < 16; i++) {
      let value = 0n
      for (let b = 0; b < 8; b++) value = (value << 8n) | BigInt(block[offset + i * 8 + b]!)
      w.push(value)
    }
    for (let i = 16; i < 80; i++) {
      const w15 = word(w, i - 15)
      const w2 = word(w, i - 2)
      const s0 = rotr(w15, 1n) ^ rotr(w15, 8n) ^ (w15 >> 7n)
      const s1 = rotr(w2, 19n) ^ rotr(w2, 61n) ^ (w2 >> 6n)
      w.push((word(w, i - 16) + s0 + word(w, i - 7) + s1) & MASK)
    }
    // The working variables a..h, shifted one place along each round.
    let v = [...hash]
    for (let i = 0; i < 80; i++) {
      const a = word(v, 0), b = word(v, 1), c = word(v, 2), d = word(v, 3)
      const e = word(v, 4), f = word(v, 5), g = word(v, 6), h = word(v, 7)
      const t1 = (h + (rotr(e, 14n) ^ rotr(e, 18n) ^ rotr(e, 41n)) + ((e & f) ^ (~e & g & MASK)) + word(K, i) + word(w, i)) & MASK
      const t2 = ((rotr(a, 28n) ^ rotr(a, 34n) ^ rotr(a, 39n)) + ((a & b) ^ (a & c) ^ (b & c))) & MASK
      v = [(t1 + t2) & MASK, a, b, c, (d + t1) & MASK, e, f, g]
    }
    v.forEach((value, i) => {
      hash[i] = (word(hash, i) + value) & MASK
    })
  }
  const digest = new Uint8Array(64)
  hash.forEach((value, i) => {
    for (let b = 0; b < 8; b++) digest[i * 8 + b] = Number((value >> BigInt(56 - b * 8)) & 0xffn)
  })
  return digest
}
