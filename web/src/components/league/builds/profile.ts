/**
 * A category league's season, category by category: what you take most weeks, and what you never do.
 *
 * The evidence for a build. Opens on the answer — the categories you lose
 * most weeks — then one strip of each category's record, and the week-by-week
 * grid behind "All weeks". Renders nothing in a points league, or before a
 * week is settled: the profile is then empty.
 */
import { UiSchema } from "@effect/ui";
import { Html } from "@effect/ui/html";
import { Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { Card, CardHeader } from "@/components/ui/card";
import { PINNED, Table, Td, Th, pinStyle } from "@/components/ui/table";
import { ToneMark } from "@/components/ui/tone-mark";
import { GetProfile } from "@/lib/queries/builds";
import type { Answer, LeagueApi } from "@/lib/queries/cache";
import type { Stat } from "@/lib/types";
import { cn } from "@/lib/utils";

const CategoryProfileMessage = UiSchema.TaggedEnum({ ToggledWeeks: {} });

type Profile = Answer<LeagueApi["profile"]>;

type Total = Profile["totals"][number];

type Result = Profile["weeks"][number]["results"][string];

/** How a week's category reads in the grid: a letter, so the result is never in colour alone. */
const LETTER: Readonly<Record<Result, string>> = { won: "W", lost: "L", drawn: "T" };

const TONE: Readonly<Record<Result, Stat["tone"]>> = { won: "good", lost: "warning", drawn: "neutral" };

const WORD: Readonly<Record<Result, string>> = { won: "won", lost: "lost", drawn: "tied" };

/** The week column's width, pinned while the categories scroll sideways on a phone. */
const PIN = ["4.5rem"] as const;

export const CategoryProfile = Html.component({
  name: "CategoryProfile",
  props: Schema.Struct({ competition: Schema.String, league: Schema.String }),
  model: Schema.Struct({ open: Schema.Boolean }),
  message: CategoryProfileMessage,
  queries: {
    profile: { query: GetProfile, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
  },
  restore: false,
}).make({
  init: () => ({ open: false }),
  update: { ToggledWeeks: ($) => $.evolve({ open: !$.model.open }) },
  view: (h, model) => {
    const result = h.queries.profile;
    const profile = AsyncResult.isSuccess(result) ? result.value : null;

    if (profile === null || profile.totals.length === 0) return h.div.class("contents");

    return Card(h).children(
      CardHeader(h).children(h.span("Categories"), h.span(`${profile.weeks.length} weeks`)),
      h.p.class("px-4 pt-3 text-[14px] font-semibold").children(verdict(profile.totals)),
      h.div
        .class("flex flex-wrap gap-x-4 gap-y-2 px-4 py-3")
        .children(
          profile.totals.map((total) =>
            h.span
              .key(total.name)
              .class("flex flex-col items-start font-mono text-[12px]")
              .children(
                h.span.class("text-muted-foreground").children(total.name),
                ToneMark(h, {
                  value: record(total),
                  tone: total.won > total.lost ? "good" : total.lost > total.won ? "warning" : "neutral",
                  label: `${total.name}: won ${total.won}, lost ${total.lost}, tied ${total.tied}`,
                }),
              ),
          ),
        ),
      h.button
        .attrs({
          type: "button",
          "aria-expanded": model.open ? "true" : "false",
          class: "w-full border-t border-border px-4 py-2.5 text-left text-[12.5px] text-muted-foreground hover:bg-muted max-md:min-h-11",
        })
        .on("click", CategoryProfileMessage.ToggledWeeks())
        .on("keydown", () => undefined)
        .children(model.open ? "Hide weeks" : "All weeks ›"),
      model.open &&
        Table(h).children(
          h.thead.children(
            h.tr.children(
              Th(h, PINNED).style(pinStyle(PIN, 0)).children("Week"),
              profile.totals.map((total) => Th(h, "px-2 text-center").key(total.name).children(total.name)),
            ),
          ),
          h.tbody.children(
            profile.weeks.map((week) =>
              h.tr.key(String(week.week)).children(
                Td(h, cn(PINNED, "font-mono text-muted-foreground")).style(pinStyle(PIN, 0)).children(week.label),
                profile.totals.map((total) => {
                  const result = week.results[total.name];

                  return Td(h, "px-2 text-center font-mono")
                    .key(total.name)
                    .children(
                      result &&
                        ToneMark(h, {
                          value: LETTER[result],
                          tone: TONE[result],
                          marks: { good: "", warning: "", neutral: "" },
                          label: `${week.label} ${total.name}: ${WORD[result]}`,
                        }),
                    );
                }),
              ),
            ),
          ),
        ),
    );
  },
});

/** A category's season as a record is said: '1-5', and '1-4-1' only where a week was tied. */
export function record(total: Total): string {
  const base = `${total.won}-${total.lost}`;

  return total.tied ? `${base}-${total.tied}` : base;
}

/** The answer: the categories you lose most weeks — two in three or more — or that none is. */
export function verdict(totals: readonly Total[]): string {
  const losing = totals.filter((total) => {
    const weeks = total.won + total.lost + total.tied;

    return weeks > 0 && total.lost * 3 >= weeks * 2;
  });

  if (losing.length === 0) return "No category lost most weeks";

  return `Losing ${joined(losing.map((total) => total.name))} most weeks`;
}

function joined(names: readonly string[]): string {
  return names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}
