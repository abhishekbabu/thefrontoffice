import { Py } from "@fo/domain"

/** What a prompt says of the players the manager marked untouchable (`competitions/untouchables.py`). */

/** The line naming who is untouchable; none where nobody is, so a prompt without one reads as it did. */
export const note = (names: Iterable<string>): Array<string> => {
  const sorted = Py.sorted(names, (name) => name)
  if (sorted.length === 0) return []
  return [
    `Untouchable — the manager's to keep, whatever the figures; never suggest dropping, trading or selling: ${sorted.join(", ")}.`,
  ]
}
