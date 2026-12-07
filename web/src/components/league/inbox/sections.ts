/**
 * The inbox split by league, as the landing page cards it.
 *
 * The server sends the leagues in order — pinned, then private, then public —
 * and the items soonest lock first; this gives each league its own items and
 * sets apart the public leagues nobody pinned, since what they ask is routine.
 */
import { percent } from "@/lib/format";
import { lockLabel } from "@/lib/locks";
import type { Inbox, InboxItem } from "@/lib/queries/inbox";

/** One league as the inbox reads it: where you stand, and how it is pinned. */
export type LeagueBrief = Inbox["leagues"][number];

/** A league with its own items, soonest lock first. */
export interface Section {
  brief: LeagueBrief;
  items: InboxItem[];
}

/** Each league with its items, split into those carded alone and the public ones nobody pinned. */
export function sections(inbox: Inbox) {
  const all: Section[] = inbox.leagues.map((brief) => ({
    brief,
    items: inbox.items.filter((item) => item.key === brief.key && item.league_id === brief.league_id),
  }));

  return {
    own: all.filter((s) => s.brief.pinned || !s.brief.public),
    public: all.filter((s) => !s.brief.pinned && s.brief.public),
  };
}

/** The first item still to lock, of those that say when they lock. */
export function nextLock(items: readonly InboxItem[], now: number): InboxItem | undefined {
  const at = (item: InboxItem) => (item.action.deadline === null ? Number.NaN : Date.parse(item.action.deadline.at));

  return items.filter((item) => at(item) > now).sort((a, b) => at(a) - at(b))[0];
}

/** When `item` locks, as its row says it. */
export const lockOf = (item: InboxItem, now: number) => lockLabel(item.action.deadline, item.action.when, now);

/** Where the week stands, in one line: "Week 7 · vs Lizzo · 7-5 · 12% to win · 1 of 3 adds left". */
export function standing(brief: LeagueBrief): string {
  return [
    brief.window,
    brief.opponent && `vs ${brief.opponent}`,
    brief.record,
    // Without a forecast, the league's own line stands in: a rank, a format.
    brief.win === null ? brief.detail : `${percent(brief.win)} to win`,
    ...brief.budget.map((b) => b.label),
  ]
    .filter(Boolean)
    .join(" · ");
}
