import type { View } from "@effect/ui";
import type { Html } from "@effect/ui/html";
import { FreshnessDot } from "@/components/league/freshness/dot";
import { Refresh } from "@/components/league/freshness/refresh";
import { LeagueSwitcher } from "@/components/league/switcher/switcher";
import { ExternalLink } from "@/components/ui/controls/external-link";
import { pressable } from "@/lib/motion/press";
import { href } from "@/lib/route";
import { LEAGUE_TABS } from "@/lib/nav/sections";
import type { Competition, League } from "@/lib/types";
import { cn } from "@/lib/utils";
import { VIEW_LABELS, offers } from "@/lib/views";

/**
 * The bar that says where you are and what you can do from here.
 *
 * Pinned, because both halves stay relevant the whole way down a page: on a
 * long one the title is what a figure belongs to, and the controls are the way
 * out. Opaque rather than translucent — content scrolling visibly underneath
 * a title reads as two pages at once.
 *
 * `leading` sits before the title, which is where a control that leaves the
 * page belongs: back is upstream of where you are, and reads that way to the
 * left of the name of it.
 */
export function PageHeader<
  M,
  L extends View.Children<M> = [],
  C extends View.Children<M> = [],
  T extends View.Children<M> = [],
  B extends View.Children<M> = [],
>(
  h: Html.H<M>,
  {
    title,
    heading,
    meta,
    leading,
    href,
    hrefLabel,
    below,
    children,
  }: {
    title: string;
    /** Drawn in place of the title, as its own `<h1>`: a league's name that switches league. */
    heading?: T | undefined;
    meta?: string | undefined;
    /** A row under the bar, inside it: a page's tabs. */
    below?: B | undefined;
    leading?: L | undefined;
    /** The platform this thing lives on, opened in a new tab. */
    href?: string | undefined;
    hrefLabel?: string | undefined;
    children?: C | undefined;
  },
) {
  // The bar spans the column; what is in it keeps to the page's width
  // (`--page-max`), so the controls sit over the content they act on rather
  // than at the far edge of a wide screen.
  return h.header.attrs({ "data-bleed": "", class: "sticky top-0 z-20 border-b border-border bg-background" }).children(
    // On a phone one line where it fits: the name, then the page's own
    // controls, with the meta line and the way across to the platform left
    // to the wider screen.
    // Where the name is a switcher the line never wraps on a phone: the name
    // gives way, truncated, to the controls beside it.
    h.div.class(cn("flex mx-auto max-w-(--page-max) flex-wrap items-center justify-between gap-x-3 gap-y-2 px-4 py-2.5 md:px-5 md:py-4", heading && "max-md:flex-nowrap max-md:gap-x-2")).children(
      h.div.class("flex min-w-0 items-center gap-3").children(
        leading,
        h.div.class("min-w-0").children(
          // On the name's own line rather than after the block: the meta line
          // is much the longer of the two, so a link placed after both drifts
          // out to the far right and stops reading as belonging to the name.
          h.div.class("flex min-w-0 items-center gap-1").children(
            heading ?? h.h1.class("truncate font-display text-[21px] font-semibold leading-tight tracking-tight").children(title),
            href &&
              ExternalLink(h, {
                key: "platform",
                props: { href, label: hrefLabel ?? "Open on the platform", class: cn("h-6 shrink-0 px-1", heading && "max-md:hidden") },
              }),
          ),
          meta && h.p.class(cn("mt-0.5 font-mono text-[12px] text-muted-foreground", heading && "max-md:hidden")).children(meta),
        ),
      ),
      children,
    ),
    below,
  );
}

/**
 * The header for a page about a league, which is most of them.
 *
 * Four panels set the same four props, and each spelled the link's label out
 * again — so the one sentence a screen reader hears for "open this on the
 * platform" lived in four places and could drift in any of them. `meta`
 * defaults to the league's own detail line, which is what three of the four
 * wanted; the week overrides it to lead with the window.
 */
export function LeagueHeader<M, C extends View.Children<M> = []>(
  h: Html.H<M>,
  {
    competition,
    league,
    meta,
    tab,
    children,
  }: {
    competition: Competition;
    league: League;
    meta?: string | undefined;
    /** The League page's tab this is, which puts the tabs under the bar. */
    tab?: LeagueTab | undefined;
    children?: C | undefined;
  },
) {
  return PageHeader(h, {
    title: league.name,
    // The name is the league switcher, with how current it is beside it on a phone,
    // where the banner's row above the page is one line too many.
    heading: [
      h.span.class("flex min-w-0 items-center gap-2").children(
        LeagueSwitcher(h, { key: "switcher", props: { competition, league } }),
        competition.dates_reads &&
          h.span
            .class("flex md:hidden")
            .children(FreshnessDot(h, { key: "freshness", props: { competition, league: league.league_id } })),
      ),
    ],
    meta: meta ?? league.detail,
    href: league.url,
    hrefLabel: `Open ${league.name} on the platform`,
    below: [tab && LeagueTabs(h, competition, league, tab)],
    children: [
      // On a phone the steppers' short form, a week's and a day's side by side
      // on the name's line; wrapping only on a wider screen with more to say.
      h.div
        .class("flex shrink-0 flex-wrap items-center gap-2 max-md:flex-nowrap max-md:gap-1")
        .children(
          children,
          // Where the freshness banner shows, the refresh is its, so a page has one.
          competition.refreshes &&
            !competition.dates_reads &&
            Refresh(h, { key: "refresh", props: { competition: competition.key, league: league.league_id } }),
        ),
    ],
  });
}

type LeagueTab = (typeof LEAGUE_TABS)[number];

/**
 * The League page's tabs: links, since each is a page with an address of its
 * own, under the bar so the page's own controls stay on its first line.
 */
function LeagueTabs<M>(h: Html.H<M>, competition: Competition, league: League, current: LeagueTab) {
  return h.nav
    .attrs({ "aria-label": "League", class: "mx-auto flex max-w-(--page-max) gap-1 overflow-x-auto px-4 pb-2 md:px-5" })
    .children(
      LEAGUE_TABS.filter((t) => offers(competition, t)).map((t) =>
        h.a
          .key(t)
          .attrs({
            href: href(competition.key, league.league_id, t),
            "aria-current": t === current ? "page" : undefined,
            class: cn(
              "flex shrink-0 items-center rounded-md px-3 py-1.5 text-[13px] font-medium max-md:min-h-11",
              pressable,
              t === current ? "bg-secondary text-foreground" : "text-muted-foreground hover:bg-muted",
            ),
          })
          .children(VIEW_LABELS[t]),
      ),
    );
}
