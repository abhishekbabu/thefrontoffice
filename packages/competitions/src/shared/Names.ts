/**
 * Matching player names across platforms: `competitions/names.py`.
 *
 * Platforms rarely share an identifier, so a player typed by a user or
 * listed by one service is matched to another by name. Conservative: a wrong
 * match silently attributes one player's numbers to another, which is worse
 * than no match at all.
 */

const SUFFIXES = new Set(["jr", "sr", "ii", "iii", "iv", "v"])

/** His surname as printed, for saying why: 'Porter' of 'Michael Porter Jr.'; empty for no name. */
export const surname = (name: string): string => {
  const words = name.split(/\s+/).filter((word) => word !== "")
  while (words.length > 1 && SUFFIXES.has((words.at(-1) ?? "").toLowerCase().replace(/\.+$/, ""))) words.pop()
  return words.at(-1) ?? ""
}

const held = new Map<string, string>()
/** How many names `normalizeName` remembers: a week's catalogs, rosters and news, with room to spare. */
const NORMALIZED_HELD = 1 << 15

/**
 * A name reduced to a comparable key: accents, punctuation and generational
 * suffixes stripped, so "Luka Dončić", "Luka Doncic" and "Jaren Jackson Jr."
 * all match. A hyphen separates words, an apostrophe does not.
 */
export const normalizeName = (name: string): string => {
  const known = held.get(name)
  if (known !== undefined) return known
  const plain = name.normalize("NFKD").replace(/\p{Mn}/gu, "")
  const spaced = plain.toLowerCase().replaceAll("-", " ").replaceAll(".", " ")
  const cleaned = spaced.replace(/[^a-z ]/g, "")
  const found = cleaned
    .split(" ")
    .filter((part) => part !== "" && !SUFFIXES.has(part))
    .join(" ")
  if (held.size >= NORMALIZED_HELD) held.clear()
  held.set(name, found)
  return found
}
