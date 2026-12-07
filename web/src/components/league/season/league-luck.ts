/**
 * Every team's luck, luckiest first, behind an expand: the context for yours,
 * which the summary above already answers. Yours is marked in text and a rule.
 */
import type { Html } from "@effect/ui/html";
import { luckValue, rate, record, type SeasonLuck, type TeamLuck } from "@/components/league/season/figures";
import { Card } from "@/components/ui/card";
import { Disclosure } from "@/components/ui/overlays/disclosure";
import { ToneMark } from "@/components/ui/tone-mark";
import { Table, Td, Th } from "@/components/ui/table";
import { cn } from "@/lib/utils";

/** The word a team's luck earns past half a win, as the verdict's: what the table marks beside the figure. */
const MARKS = { good: " lucky", warning: " unlucky", neutral: "" } as const;

function Luck<M>(h: Html.H<M>, team: TeamLuck) {
  if (team.luck === null || team.luck === undefined) return h.span.class("text-muted-foreground").children("—");

  const tone = team.luck >= 0.5 ? "good" : team.luck <= -0.5 ? "warning" : "neutral";

  return ToneMark(h, {
    value: luckValue(team.luck),
    tone,
    marks: MARKS,
    label: `${luckValue(team.luck)}${MARKS[tone]}`,
  });
}

export function LeagueLuck<M>(h: Html.H<M>, { luck }: { luck: SeasonLuck }) {
  if (luck.teams.length < 2) return null;

  const records = luck.teams.some((team) => team.record);

  return Card(h).children(
    Disclosure(h, {
      summary: [`League luck · ${luck.teams.length} teams`],
      class: "border-t-0",
      children: [
        Table(h).children(
          h.thead.children(
            h.tr.children(
              Th(h).children("Team"),
              records && Th(h, "text-right").children("Record"),
              Th(h, "text-right").children("All-play"),
              records && Th(h, "text-right").children("Luck"),
            ),
          ),
          h.tbody.children(
            luck.teams.map((team) =>
              h.tr.key(team.team_id).children(
                Td(h, cn("max-w-[10rem] truncate", team.mine && "border-l-2 border-l-foreground font-medium")).children(
                  team.mine ? `${team.name} (you)` : team.name,
                ),
                records && Td(h, "text-right whitespace-nowrap").children(team.record ? record(team.record) : "—"),
                Td(h, "text-right whitespace-nowrap").children(`${rate(team.all_play)}`),
                records && Td(h, "text-right whitespace-nowrap").children(Luck(h, team)),
              ),
            ),
          ),
        ),
      ],
    }),
  );
}
