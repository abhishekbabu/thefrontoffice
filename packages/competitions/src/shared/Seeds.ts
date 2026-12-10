import { createHash } from "node:crypto"

/**
 * The seed a competition's simulations are played from, the same for the
 * same week (`competitions/seeds.py`): the first twelve hex digits of the
 * SHA-256 of the parts joined by colons, so the numbers hold still between
 * reloads and match the Python app's.
 */
export const seed = (...parts: ReadonlyArray<string | number>): number =>
  Number.parseInt(createHash("sha256").update(parts.join(":"), "utf8").digest("hex").slice(0, 12), 16)
