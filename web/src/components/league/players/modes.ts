/**
 * The Players page's modes: the wire, players side by side, and — where the
 * competition draws one — the schedule grid, where moves can be planned over periods the Planner, and where
 * players' shares of the game are read their usage trends.
 *
 * Compare is a mode of Players rather than a page of its own: you bring it
 * players from the wire, a drawer or the to-do list. Each mode keeps its own
 * address, so a link to any still opens it.
 */
import type { Html } from "@effect/ui/html";
import { pressable } from "@/lib/motion/press";
import { AppRoute, href } from "@/lib/route";
import { cn } from "@/lib/utils";

export type PlayersMode = "players" | "compare" | "grid" | "planner" | "trends";

const MODES: { id: PlayersMode; label: string }[] = [
  { id: "players", label: "Free agents" },
  { id: "compare", label: "Compare" },
  { id: "trends", label: "Trends" },
  { id: "grid", label: "Schedule grid" },
  { id: "planner", label: "Planner" },
];

/**
 * A link to each mode, the current one marked by its ground and by `aria-current`; the grid only where `grid`, the
 * Planner only where `planner`, Trends only where `trends`,
 * counting Fits for `position` where one is filtered to (`?position=`).
 */
export function PlayersModes<M>(
  h: Html.H<M>,
  {
    competition,
    league,
    current,
    grid = false,
    planner = false,
    trends = false,
    position = "",
  }: {
    competition: string;
    league: string;
    current: PlayersMode;
    grid?: boolean | undefined;
    planner?: boolean | undefined;
    trends?: boolean | undefined;
    position?: string | undefined;
  },
) {
  const offered = MODES.filter((mode) => (mode.id === "grid" ? grid : mode.id === "planner" ? planner : mode.id === "trends" ? trends : true));

  const link = (mode: PlayersMode) =>
    mode === "grid" && position
      ? AppRoute.print(AppRoute.View({ params: { competition, league, view: mode }, search: { position } }))
      : href(competition, league, mode);

  return h.nav.attrs({ "aria-label": "Players", class: "flex flex-wrap items-center gap-1" }).children(
    offered.map((mode) =>
      h.a
        .key(mode.id)
        .attrs({
          href: link(mode.id),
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
