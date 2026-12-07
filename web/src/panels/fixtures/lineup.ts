import type { Html } from "@effect/ui/html";
import { Badge } from "@/components/ui/badge";
import { Meta } from "@/components/ui/label";
import { ListCard, ListRow } from "@/components/ui/list";
import type { Variant } from "@/lib/tone";
import type { Slate } from "@/lib/types";

type Run = Slate["lineup"][number];

/** A difficulty as a tone: easy, middling or hard on the league's 1-5 scale; the figure says it in text too. */
const tone = (difficulty: number): Variant => (difficulty >= 4 ? "fail" : difficulty <= 2 ? "ok" : "muted");

/**
 * Your starters' matches this week, hardest first: whom each faces, home or
 * away, and how hard the league rates it. A blank says so in a word.
 */
export function LineupFixtures<M>(h: Html.H<M>, { runs, onOpen }: { runs: readonly Run[]; onOpen?: ((id: string) => M) | undefined }) {
  return ListCard(h, {
    title: "Your starters",
    count: `${runs.length} players`,
    children: runs.map((run) => {
      const games = run.weeks[0]?.games ?? [];

      return ListRow(h, { onClick: onOpen?.(run.player_id), class: "items-center" })
        .key(run.player_id)
        .children(
          h.span.class("min-w-0 flex-1 truncate").children(run.player),
          Meta(h, { class: "shrink-0 max-sm:hidden" }).children(run.detail),
          games.length === 0
            ? Badge(h, { variant: "warn", appearance: "status", class: "shrink-0" }).children("blank")
            : games.map((g, i) =>
                Badge(h, { variant: tone(g.difficulty), appearance: "label", class: "shrink-0 tabular-nums" })
                  .key(`${g.opponent}-${i}`)
                  .children(`${g.opponent} (${g.home ? "H" : "A"}) ${g.difficulty}`),
              ),
        );
    }),
  });
}
