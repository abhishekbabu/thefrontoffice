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
import { TAB_ROW, tabClass, tabLabel } from "@/components/ui/controls/tabs";
import { AppRoute, href } from "@/lib/route";
import { cn } from "@/lib/utils";
import { offers } from "@/lib/views";

export type PlayersMode = "players" | "compare" | "grid" | "planner" | "trends";

/** Each mode's name, and on a phone its short one where the whole would push a mode to a second line. */
const MODES: { id: PlayersMode; label: string; short?: string }[] = [
  { id: "players", label: "Free agents", short: "Wire" },
  { id: "compare", label: "Compare" },
  { id: "trends", label: "Trends" },
  { id: "grid", label: "Schedule grid", short: "Grid" },
  { id: "planner", label: "Planner" },
];

/**
 * A link to each mode the competition offers (`offers`, as the navigation reads it), the current one marked by its
 * ground and by `aria-current`, counting Fits for `position` where one is filtered to (`?position=`).
 */
export function PlayersModes<M>(
  h: Html.H<M>,
  {
    competition,
    league,
    current,
    position = "",
  }: {
    competition: Parameters<typeof offers>[0] & { key: string };
    league: string;
    current: PlayersMode;
    position?: string | undefined;
  },
) {
  const { key } = competition;
  const offered = MODES.filter((mode) => offers(competition, mode.id));

  const link = (mode: PlayersMode) =>
    mode === "grid" && position
      ? AppRoute.print(AppRoute.View({ params: { competition: key, league, view: mode }, search: { position } }))
      : href(key, league, mode);

  // Every mode on screen: short names on a phone, and a second line before any is hidden past the edge.
  return h.nav.attrs({ "aria-label": "Players", class: TAB_ROW }).children(
    offered.map((mode) =>
      h.a
        .key(mode.id)
        .attrs({
          href: link(mode.id),
          "aria-current": mode.id === current ? "page" : undefined,
          class: cn(tabClass(mode.id === current), mode.id === current && "bg-secondary"),
        })
        .children(tabLabel(h, mode)),
    ),
  );
}
