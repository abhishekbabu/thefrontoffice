/**
 * How the league's projections fared on your players: one line naming where
 * they miss most, and the misses by position and by player behind an expand.
 */
import type { Html } from "@effect/ui/html";
import { Meta } from "@/components/ui/label";
import { Disclosure } from "@/components/ui/overlays/disclosure";
import { Table, Td, Th } from "@/components/ui/table";
import { signed } from "@/lib/format";
import type { Accuracy } from "@/lib/queries/moves";

type Errors = NonNullable<Accuracy["projections"]>;

type Miss = Errors["positions"][number];

/** The players' rows the expand lists: the furthest off either way, enough to see a pattern. */
const PLAYERS = 8;

/** "+12%", "−40%": scored against projected. */
function lean(miss: Miss): string {
  return `${signed(miss.lean * 100, 0)}%`;
}

/**
 * "Sleeper misses most at TE: 6.0 a game, −40%": the position its projections
 * miss furthest, and which way. Null before any game was projected.
 */
export function projectionLine(errors: Errors): string | null {
  const worst = errors.positions[0];

  if (!worst) return null;

  return `${errors.source} misses most at ${worst.label}: ${worst.miss.toFixed(1)} a game, ${lean(worst)}`;
}

/** The line — left out where it already heads the page (`lead`) — then every position's and the furthest
 * players' misses behind an expand. */
export function Projections<M>(h: Html.H<M>, errors: Errors, lead = false) {
  const line = projectionLine(errors);

  if (!line) return null;

  const rows = (misses: readonly Miss[]) =>
    misses.map((miss) =>
      h.tr.key(miss.player_id || miss.label).children(
        Td(h).children(miss.label),
        Td(h, "text-right tabular-nums").children(String(miss.games)),
        Td(h, "text-right tabular-nums").children(miss.miss.toFixed(1)),
        Td(h, "text-right tabular-nums").children(lean(miss)),
      ),
    );

  return [
    !lead &&
      h.p.key("projections").class("border-t border-border px-4 py-2 text-[13px]").children(
        line,
        Meta(h, { class: "ml-2" }).children(`${errors.games} games`),
      ),
    Disclosure(h, {
      summary: ["Projection error"],
      children: [
        h.div.class("overflow-x-auto").children(
          Table(h).children(
            h.thead.children(
              h.tr.children(
                Th(h).children("By"),
                Th(h, "text-right").children("G"),
                Th(h, "text-right").children("Miss"),
                Th(h, "text-right").children("Lean"),
              ),
            ),
            h.tbody.children(rows(errors.positions), rows(errors.players.slice(0, PLAYERS))),
          ),
        ),
      ],
    }),
  ];
}
