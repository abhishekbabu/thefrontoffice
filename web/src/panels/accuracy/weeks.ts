/**
 * Each week the win chances are read on, marked by where its chance came from:
 * the call as kept, or the week replayed after the fact where no call was kept
 * before it began. A replay is a hindcast, never a call, so it is named one.
 */
import type { Html } from "@effect/ui/html";
import { Badge } from "@/components/ui/badge";
import { Meta } from "@/components/ui/label";
import { Disclosure } from "@/components/ui/overlays/disclosure";
import { Table, Td, Th } from "@/components/ui/table";
import type { Accuracy } from "@/lib/queries/moves";

type Week = Accuracy["history"][number];

/** "won", "lost" or "drawn"; "pending" before the week settles. */
function result(week: Week): string {
  if (week.result === null || week.result === undefined) return "pending";

  return week.result === 1 ? "won" : week.result === 0 ? "lost" : "drawn";
}

/** "35 weeks settled · 6 replayed": how many weeks the chances are read on, and how many of those are hindcasts. */
export function settledLine(settled: number, history: readonly Week[]): string {
  const replayed = history.filter((week) => week.replayed && week.result !== null && week.result !== undefined).length;

  return replayed ? `${settled} weeks settled · ${replayed} replayed` : `${settled} weeks settled`;
}

/** Every week, newest first, behind an expand: its chance, how it went, and whether that chance was called or replayed. */
export function Weeks<M>(h: Html.H<M>, history: readonly Week[]) {
  if (history.length === 0) return null;

  return Disclosure(h, {
    summary: [`All weeks (${history.length})`],
    children: [
      h.div.class("overflow-x-auto").children(
        Table(h).children(
          h.thead.children(
            h.tr.children(
              Th(h).children("Week"),
              Th(h, "text-right").children("Said"),
              Th(h, "w-full").children("Result"),
              Th(h, "text-right").children("From"),
            ),
          ),
          h.tbody.children(
            history.map((week) =>
              h.tr.key(`${week.week}`).children(
                Td(h, "tabular-nums").children(String(week.week)),
                Td(h, "text-right tabular-nums").children(`${Math.round(week.win * 100)}%`),
                Td(h, "w-full").children(result(week)),
                Td(h, "whitespace-nowrap text-right").children(
                  week.replayed ? Badge(h).children("replayed") : Meta(h).children("called"),
                ),
              ),
            ),
          ),
        ),
      ),
    ],
  });
}
