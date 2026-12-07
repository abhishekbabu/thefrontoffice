/**
 * The Players page's two modes: the wire, and players side by side.
 *
 * Compare is a mode of Players rather than a page of its own: you bring it
 * players from the wire, a drawer or the to-do list. Each mode keeps its own
 * address, so a link to either still opens it.
 */
import type { Html } from "@effect/ui/html";
import { pressable } from "@/lib/motion/press";
import { href } from "@/lib/route";
import { cn } from "@/lib/utils";

export type PlayersMode = "free-agents" | "compare";

const MODES: { id: PlayersMode; label: string }[] = [
  { id: "free-agents", label: "Free agents" },
  { id: "compare", label: "Compare" },
];

/** A link to each mode, the current one marked by its ground and by `aria-current`. */
export function PlayersModes<M>(
  h: Html.H<M>,
  { competition, league, current }: { competition: string; league: string; current: PlayersMode },
) {
  return h.nav.attrs({ "aria-label": "Players", class: "flex items-center gap-1" }).children(
    MODES.map((mode) =>
      h.a
        .key(mode.id)
        .attrs({
          href: href(competition, league, mode.id),
          "aria-current": mode.id === current ? "page" : undefined,
          class: cn(
            "flex items-center rounded-md px-3 py-1.5 text-[13px] font-medium max-md:min-h-11",
            pressable,
            mode.id === current ? "bg-secondary text-foreground" : "text-muted-foreground hover:bg-muted",
          ),
        })
        .children(mode.label),
    ),
  );
}
