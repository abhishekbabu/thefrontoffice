/**
 * The landing page's leagues, one card each: where the week stands in one line,
 * then the league's best add, its first few items, one line each, and the public leagues
 * nobody pinned folded into one card.
 */
import type { Html } from "@effect/ui/html";
import { URGENCY } from "@/components/league/action-row";
import { gained } from "@/components/league/matchup/todo-line";
import { pickupLabel } from "@/components/league/moves/marks";
import { PinToggle } from "@/components/league/inbox/pin";
import { type LeagueBrief, lockOf, nextLock, type Section, standing } from "@/components/league/inbox/sections";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { ExternalLink } from "@/components/ui/controls/external-link";
import { Icon } from "@/components/ui/icon";
import { Meta } from "@/components/ui/label";
import { ListRow } from "@/components/ui/list";
import { Disclosure } from "@/components/ui/overlays/disclosure";
import { CardNote } from "@/components/ui/state";
import type { InboxItem } from "@/lib/queries/inbox";

/** Items a card lists before the rest are left to the league itself. */
const SHOWN = 3;

/** What the caller does on a click: open a league, or the league an item is from. */
export interface Opens<M> {
  league: (brief: LeagueBrief) => M;
  item: (item: InboxItem) => M;
}

/**
 * When each listed item locks, as its row says it — none where every row would say the same far-off day: a
 * gameweek's deadline, already in the league's line, read three times over. A countdown is always said.
 */
function lockLabels(items: readonly InboxItem[], now: number): string[] {
  const labels = items.map((item) => lockOf(item, now));
  const shared = labels.length > 1 && labels.every((label, i) => label === labels[0] && label === items[i]!.action.when);

  return shared ? labels.map(() => "") : labels;
}

/** Which decision an item is, as its row is keyed: its key, or its title where it has none. */
const itemKey = (action: InboxItem["action"]) => action.key || action.title;

/**
 * The league's best add on one line — what it is for, who comes in and goes, what he adds — opening the league,
 * whose to-do list says why. Nothing where the league offers none.
 */
function StreamRow<M>(h: Html.H<M>, { brief, id, open }: { brief: LeagueBrief; id: string; open: M }) {
  const { stream } = brief;

  if (!stream?.pickup) return null;

  // One line on a wide screen; on a phone the label and gain head it and the move takes the whole width under them,
  // since who goes is half the answer and a column beside the gain cut it to a name.
  return ListRow(h, { class: "items-center max-sm:flex-wrap max-sm:gap-y-1", onClick: open })
    .key(`${id}/stream`)
    .children(
      // Its own shade, apart from the urgencies' below it; the word carries what it is.
      Badge(h, { variant: stream.pickup === "keeper" ? "ok" : "muted", appearance: "pill", class: "shrink-0" }).children(
        pickupLabel(stream.pickup),
      ),
      h.span.class("min-w-0 flex-1 max-sm:order-last max-sm:basis-full max-sm:line-clamp-2 sm:truncate").children(stream.title),
      stream.gain &&
        h.span.class("shrink-0 font-mono text-[12px] font-semibold tabular-nums max-sm:ml-auto").children(gained(stream.gain)),
    );
}

/** A league's header row, its best add, its other items one line each, and "+n more" into the league. */
function LeagueSection<M>(h: Html.H<M>, { section, now, opens }: { section: Section; now: number; opens: Opens<M> }) {
  const { brief } = section;
  const id = `${brief.key}/${brief.league_id}`;
  // The add said once, on its own line: the item it also is leaves the list below it.
  const streamed = brief.stream?.pickup ? itemKey(brief.stream) : null;
  const items = section.items.filter((item) => itemKey(item.action) !== streamed);
  const more = items.length - SHOWN;
  const locks = lockLabels(items.slice(0, SHOWN), now);

  return h.div.key(id).class("animate-list-item").children(
    // A row, not a button: the link out and the pin sit inside it, and a control inside a button is two controls a
    // screen reader cannot tell apart. The button's hit area is stretched over the row instead.
    h.div.class("relative flex items-center gap-2 px-4 py-3 transition-colors hover:bg-muted motion-reduce:transition-none").children(
      h.button
        .attrs({ type: "button", class: "min-w-0 flex-1 text-left after:absolute after:inset-0 after:content-['']" })
        .on("click", opens.league(brief))
        .children(
          h.div.class("truncate font-display text-[15px] font-semibold tracking-tight").children(brief.league),
          Meta(h, { as: "div", class: "mt-0.5 truncate" }).children(standing(brief)),
          // Only while this week's results can settle your playoff place: the Season tab says the rest.
          brief.race && h.div.class("mt-0.5 truncate text-[12.5px] font-medium text-foreground").children(brief.race),
        ),
      PinToggle(h, {
        key: `pin/${id}`,
        props: { competition: brief.key, league: brief.league_id, name: brief.league, pinned: brief.pinned },
      }),
      ExternalLink(h, {
        key: `out/${id}`,
        props: { href: brief.url, label: `Open ${brief.league} on the platform`, class: "relative z-10" },
      }),
      Icon(h, "chevron-right", { class: "size-4 shrink-0 text-muted-foreground" }),
    ),
    items.length === 0 && streamed === null
      ? h.div.class("border-t border-border").children(CardNote(h).children("Nothing to do"))
      : h.ul.class("flex flex-col border-t border-border").children(
          StreamRow(h, { brief, id, open: opens.league(brief) }),
          ...items.slice(0, SHOWN).map((item, i) =>
            ListRow(h, { class: "items-center", onClick: opens.item(item) })
              .key(`${id}/${itemKey(item.action)}`)
              .children(
                Badge(h, { variant: URGENCY[item.action.urgency].variant, class: "shrink-0" }).children(
                  URGENCY[item.action.urgency].label,
                ),
                h.span.class("min-w-0 flex-1 truncate").children(item.action.title),
                locks[i] && Meta(h, { class: "shrink-0" }).children(locks[i]),
              ),
          ),
          more > 0 &&
            ListRow(h, { onClick: opens.league(brief) })
              .key(`${id}/more`)
              .children(Meta(h).children(`+${more} more`)),
        ),
  );
}

/** One league to a card. */
export function LeagueCard<M>(h: Html.H<M>, props: { section: Section; now: number; opens: Opens<M> }) {
  return h.div
    .key(`card/${props.section.brief.key}/${props.section.brief.league_id}`)
    .children(Card(h, "overflow-hidden").children(LeagueSection(h, props)));
}

/** The public leagues nobody pinned, in one card: how many items are due now, and the first lock. Open for each. */
export function PublicCard<M>(h: Html.H<M>, { sections: all, now, opens }: { sections: Section[]; now: number; opens: Opens<M> }) {
  const items = all.flatMap((s) => s.items);
  const urgent = items.filter((item) => item.action.urgency === "now").length;
  const first = nextLock(items, now);

  const summary = [
    `${all.length} public ${all.length === 1 ? "league" : "leagues"}`,
    items.length === 0 ? "nothing to do" : `${urgent} now`,
    first && `first: ${lockOf(first, now)}`,
  ]
    .filter(Boolean)
    .join(" · ");

  return h.div.key("card/public").children(
    Card(h, "overflow-hidden").children(
      Disclosure(h, {
        summary: [summary],
        class: "border-t-0",
        children: [
          h.div
            .class("flex flex-col divide-y divide-border border-t border-border")
            .children(all.map((section) => LeagueSection(h, { section, now, opens }))),
        ],
      }),
    ),
  );
}
