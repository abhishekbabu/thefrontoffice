import type { DiskCache } from "@fo/platforms"
import { type Duration, Effect, Option } from "effect"

/**
 * What a kept thing is about, and the scopes kept under a competition's
 * former name: `storage/scopes.py` and the scope half of `application/answers.py`.
 *
 * Kept answers and to-do decisions were once filed under a competition's
 * display label, `scout:NFL (Sleeper):<league>`, and are now filed under its
 * registry key, `scout:nfl-sleeper:<league>`. A store reading a scope it has
 * nothing under looks once more under the former name, and files what it
 * finds under the current one, so nothing kept is lost to the rename.
 */

export const SEPARATOR = ":"

/** What a kept thing is about: the kind, then the competition's registry key, then whose and of what. */
export const scope = (kind: string, competition: string, ...about: ReadonlyArray<string>): string =>
  [kind, competition, ...about].join(SEPARATOR)

/** `text` taken apart as `scope` put it together; nothing for a string it could not have made. */
export const parts = (text: string): Option.Option<readonly [kind: string, competition: string, about: ReadonlyArray<string>]> => {
  const [kind = "", competition, ...about] = text.split(SEPARATOR)
  return competition === undefined ? Option.none() : Option.some([kind, competition, about] as const)
}

/**
 * Each registry key's label as it read when things were filed under it.
 * History, so spelled out rather than read off the registry, whose labels
 * are free to change.
 */
export const FORMER_NAMES: Readonly<Record<string, string>> = {
  "nba-yahoo": "NBA (Yahoo)",
  "nfl-sleeper": "NFL (Sleeper)",
  "premier-league-fpl": "FPL (Fantasy Premier League)",
}

/** `text` as it was spelled before its competition was renamed; nothing where it never was. */
export const former = (text: string): Option.Option<string> =>
  Option.flatMap(parts(text), ([kind, competition, about]) =>
    Option.map(Option.fromNullishOr(FORMER_NAMES[competition]), (old) => scope(kind, old, ...about)),
  )

/**
 * What `cache` holds for `text` within `keepFor`, falling back once to its
 * former spelling. Only a scope with nothing at all under it falls back: one
 * emptied since is an answer. What is found under the former name is refiled
 * under the current one, keeping when it was first stored, where this server
 * writes that key; otherwise the Python app refiles it the next time it looks.
 */
export const read = (cache: DiskCache.DiskCache, text: string, keepFor: Duration.Duration): Effect.Effect<Option.Option<unknown>> =>
  Effect.gen(function* () {
    const hit = yield* cache.lookup(text, keepFor)
    if (Option.isSome(hit)) return Option.some(hit.value.value)
    const old = former(text)
    if (Option.isNone(old)) return Option.none()
    const found = yield* cache.lookup(old.value, keepFor)
    if (Option.isNone(found)) return Option.none()
    yield* cache.set(text, found.value.value, found.value.storedAt).pipe(Effect.ignore)
    return Option.some(found.value.value)
  })
