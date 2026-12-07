/**
 * The build a ranking was made under, said in one line where it is applied —
 * Players by your needs, Trades — with the way to change it. Nothing where
 * no category is punted: every ranking then weighs them all.
 */
import type { Html } from "@effect/ui/html";
import { named } from "@/components/league/builds/build";
import { href } from "@/lib/route";
import type { Competition } from "@/lib/types";
import { cn } from "@/lib/utils";
import { offers } from "@/lib/views";

/** Where a build is changed: the league's Season tab, where the competition offers one; nowhere otherwise. */
export function changeAt(competition: Competition, league: string): string | undefined {
  return offers(competition, "season") ? href(competition.key, league, "season") : undefined;
}

export function BuildApplied<M>(
  h: Html.H<M>,
  { punted, change, class: extra }: { punted: readonly string[]; change?: string | undefined; class?: string | undefined },
) {
  return (
    punted.length > 0 &&
    h.p
      .class(cn("text-[12.5px] text-muted-foreground", extra))
      .children(
        `Ranked under ${named(punted)}`,
        change &&
          h.span.children(
            " · ",
            h.a.attrs({ href: change, class: "underline underline-offset-2 hover:text-foreground" }).children("change"),
          ),
      )
  );
}
