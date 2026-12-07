/**
 * The landing page's leagues, one card each: where the week stands in one line,
 * then the league's first few items, one line each, and the public leagues
 * nobody pinned folded into one card.
 */
import type { Html } from "@effect/ui/html";
import { URGENCY } from "@/components/league/action-row";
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

/** A league's header row, its items one line each, and "+n more" into the league. */
function LeagueSection<M>(h: Html.H<M>, { section, now, opens }: { section: Section; now: number; opens: Opens<M> }) {
  const { brief, items } = section;
  const id = `${brief.key}/${brief.league_id}`;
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
    items.length === 0
      ? h.div.class("border-t border-border").children(CardNote(h).children("Nothing to do"))
      : h.ul.class("flex flex-col border-t border-border").children(
          items.slice(0, SHOWN).map((item, i) =>
            ListRow(h, { class: "items-center", onClick: opens.item(item) })
              .key(`${id}/${item.action.key || item.action.title}`)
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
