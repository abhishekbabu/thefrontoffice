/**
 * Instants as the app writes them: each arrives as an instant so it reads in
 * the viewer's own zone, and is written here, once, rather than by each card.
 * The day an instant falls on is written as `days.ts` writes a server's day —
 * "Mon 14 Dec", "6 Dec" — so a row the browser dated never reads "Dec 14"
 * beside one the server did.
 */
import { dayLabel, dayMonth } from "@/lib/days";

/** The viewer's own calendar day an instant falls on, "2026-12-14": what `days.ts` writes. */
function localDay(when: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");

  return `${when.getFullYear()}-${pad(when.getMonth() + 1)}-${pad(when.getDate())}`;
}

function weekday(iso: string): string {
  return dayLabel(localDay(new Date(iso))).slice(0, 3);
}

/**
 * "6 Dec": the day an instant falls on, in the viewer's own zone, where the weekday adds nothing;
 * "Mon", its weekday alone, for something inside the week.
 */
export function shortDate(iso: string, part: "date" | "weekday" = "date"): string {
  return part === "weekday" ? weekday(iso) : dayMonth(localDay(new Date(iso)));
}

/** "2:05 PM" today, "Thu 2:05 PM" on another day — a recent moment, in the viewer's own zone. */
export function moment(iso: string, now: Date = new Date()): string {
  const time = clock(iso);

  return new Date(iso).toDateString() === now.toDateString() ? time : `${weekday(iso)} ${time}`;
}

/** "5:15 PM": a start time alone, in the viewer's own zone, for a row that already says the day. */
export function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

const WEEK_MS = 6 * 86_400_000;

/**
 * When a game starts, short enough for a lineup row: "today 5:15 PM", "Thu 5:15 PM" later in the
 * week, and "Sat 6 Dec 3:00 PM" beyond it, where a weekday alone would not place it; in the
 * viewer's own zone.
 */
export function startsAt(iso: string, now: Date = new Date()): string {
  const when = new Date(iso);
  const far = when.getTime() - now.getTime() > WEEK_MS;

  const day = when.toDateString() === now.toDateString() ? "today" : far ? dayLabel(localDay(when)) : weekday(iso);

  return `${day} ${clock(iso)}`;
}

/** "Sun 23 Nov, 1:00 PM" in the viewer's own zone. */
export function kickoff(iso: string): string {
  return `${dayLabel(localDay(new Date(iso)))}, ${clock(iso)}`;
}

/** How long ago an instant was, as tersely as a status line says it: "just now", "12m ago", "3h ago", "4d ago". */
export function ago(iso: string, now: Date = new Date()): string {
  const minutes = Math.floor((now.getTime() - new Date(iso).getTime()) / 60_000);

  if (minutes < 1) return "just now";

  if (minutes < 60) return `${minutes}m ago`;

  if (minutes < 60 * 24) return `${Math.floor(minutes / 60)}h ago`;

  return `${Math.floor(minutes / (60 * 24))}d ago`;
}
