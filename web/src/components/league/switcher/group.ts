/**
 * One competition's leagues in the switcher, each with where you stand in it.
 * Its own component, so each competition asks for its own leagues and one
 * platform down leaves the others listed.
 */
import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Icon } from "@/components/ui/icon";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { percent } from "@/lib/format";
import { pressable } from "@/lib/motion/press";
import { carried } from "@/lib/nav/sections";
import { ListLeagues } from "@/lib/queries/app";
import type { Inbox } from "@/lib/queries/inbox";
import { href } from "@/lib/route";
import type { Competition, League } from "@/lib/types";
import { cn } from "@/lib/utils";
import { VIEWS } from "@/lib/views";
import { wire } from "@/lib/wire";

type Status = Inbox["leagues"][number];

/**
 * Where you stand in a league, in a line: the record and this week's chance
 * where the inbox read them, else the league's own line ("1st · head-to-head").
 */
export function standing(league: League, status: Status | undefined): string {
  const parts = [status?.record ?? "", status?.win != null ? `${percent(status.win)} to win` : ""].filter(Boolean);

  return parts.length > 0 ? parts.join(" · ") : league.detail;
}

const GroupMessage = UiSchema.TaggedEnum({ ClickedLeague: {} });

/** `Picked`: a league was followed, so whatever holds the list can close it. */
export const GroupEvents = UiSchema.TaggedEnum({ Picked: {} });

export const LeagueGroup = Html.component({
  name: "LeagueGroup",
  props: Schema.Struct({
    competition: wire<Competition>(),
    /** The league on screen, by id, when it is in this competition. */
    current: Schema.NullOr(Schema.String),
    statuses: wire<Status[]>(),
    /** The page on screen, which each league's link opens the same of. */
    view: Schema.Literals(VIEWS),
  }),
  model: Schema.Null,
  message: GroupMessage,
  events: GroupEvents,
  queries: {
    leagues: { query: ListLeagues, args: ({ props }) => ({ competition: props.competition.key }) },
  },
}).make({
  init: () => null,
  update: { ClickedLeague: ($) => $.emit(GroupEvents.Picked()) },
  view: (h) => {
    const { competition, current, statuses, view } = h.props;
    const page = carried(view, competition);
    const result = h.queries.leagues;

    const row = (l: League) => {
      const here = l.league_id === current;
      const status = statuses.find((s) => s.key === competition.key && s.league_id === l.league_id);

      return h.li.key(l.league_id).children(
        h.a
          .attrs({
            href: href(competition.key, l.league_id, page),
            "aria-current": here ? "page" : undefined,
            class: cn(
              "flex min-h-11 items-center gap-2 rounded-md px-2 py-1.5 text-left",
              pressable,
              here ? "bg-accent text-accent-foreground" : "hover:bg-muted",
            ),
          })
          .on("click", GroupMessage.ClickedLeague())
          .children(
            h.span.class("min-w-0 flex-1").children(
              h.span.class("block truncate text-[13.5px] font-medium").children(l.name),
              h.span.class("block truncate font-mono text-[11px] text-muted-foreground").children(standing(l, status)),
            ),
            here && Icon(h, "check", { class: "size-4 shrink-0" }),
          ),
      );
    };

    return h.div.class("flex flex-col gap-0.5").children(
      Label(h, { as: "p", class: "px-2 pt-2 pb-1" }).children(competition.label),
      AsyncResult.isInitial(result) && Skeleton(h, "mx-2 h-9"),
      AsyncResult.isSuccess(result) && h.ul.class("flex flex-col gap-0.5").children(result.value.map(row)),
    );
  },
});
