/** The navigation's items: the rail beside the page, and the phone's bar under it. */
import type { Html } from "@effect/ui/html";
import { pressable } from "@/lib/motion/press";
import { href } from "@/lib/route";
import { SECTION, SECTION_OF, SECTIONS } from "@/lib/nav/sections";
import { cn } from "@/lib/utils";
import { offers, type View } from "@/lib/views";

export function railItem(active: boolean, extra?: string) {
  return cn(
    // A finger's height on a phone, where the rail is a menu over the page.
    "flex items-center justify-between gap-2 rounded-md px-2 py-1.5 text-left text-[13.5px] max-md:min-h-11",
    pressable,
    active ? "bg-accent font-medium text-accent-foreground" : "text-muted-foreground hover:bg-muted",
    extra,
  );
}

/**
 * A section in the phone's bottom bar: a finger's size, an equal share of the
 * width so all five fit with no scrolling, and the one on screen marked by a
 * bar along its top edge and heavier type, not by color alone.
 */
function barItem(active: boolean) {
  return cn(
    "flex min-h-11 min-w-0 flex-1 items-center justify-center px-1 text-[12.5px] whitespace-nowrap",
    pressable,
    active ? "font-semibold text-foreground shadow-[inset_0_2px_0_var(--color-foreground)]" : "text-muted-foreground",
  );
}

/**
 * The five sections of a league as links, the one holding the page on screen
 * marked: in the rail, or as the phone's bar. A section the competition does
 * not offer — Trades, where nothing finds trades — is left out.
 */
export function SectionLinks<M>(
  h: Html.H<M>,
  { competition, league, view, bar }: { competition: { key: string; finds_trades: boolean; draws_grid: boolean; plans_moves?: boolean | undefined; reads_trends?: boolean | undefined; reads_luck?: boolean | undefined; reads_race?: boolean | undefined }; league: string; view: View; bar: boolean },
) {
  return SECTIONS.filter((s) => offers(competition, SECTION[s].opens)).map((s) => {
    const active = SECTION_OF[view] === s;

    return h.a
      .key(s)
      .attrs({
        href: href(competition.key, league, SECTION[s].opens),
        class: bar ? barItem(active) : railItem(active),
        "aria-current": active ? "page" : undefined,
      })
      .children(SECTION[s].label);
  });
}
