/**
 * What players out hurt cost your weeks, in one line under the verdict: what a
 * healthy roster adds a week and the weeks it turns, who was out behind an expand.
 *
 * A healthy roster plays each player out hurt at his usual game, in the slot of
 * whoever started instead. Shown where the league fills it (`injuries`).
 */
import type { Html } from "@effect/ui/html";
import { turned } from "@/components/league/season/costs";
import type { SeasonLuck } from "@/components/league/season/figures";
import { ListRow } from "@/components/ui/list";
import { Disclosure } from "@/components/ui/overlays/disclosure";

type Injuries = NonNullable<SeasonLuck["injuries"]>;

type Absence = Injuries["absences"][number];

/** "−2.0 cats/wk", "−14.5 pts/wk": what a healthy roster adds a week, as yours lost it. */
export function perWeek(injuries: Injuries): string {
  const sign = injuries.lost > 0 ? "−" : injuries.lost < 0 ? "+" : "";

  return `${sign}${Math.abs(injuries.lost).toFixed(1)} ${injuries.unit}/wk`;
}

/** The line itself: "Injuries −2.0 cats/wk · flipped 3 of 6 wks". */
export function injuryLine(injuries: Injuries): string {
  return `Injuries ${perWeek(injuries)} · flipped ${injuries.flipped.length} of ${injuries.weeks} wk${injuries.weeks === 1 ? "" : "s"}`;
}

/** What he cost: "−120.5 pts" where weeks are won on points, else the starts a healthy lineup gave him, "15 starts". */
export function outFor(absence: Absence): string {
  if (absence.lost !== null && absence.lost !== undefined) return `−${absence.lost.toFixed(1)} pts`;

  return `${absence.started} start${absence.started === 1 ? "" : "s"}`;
}

function Row<M>(h: Html.H<M>, key: string, when: string, what: string, figure: string) {
  return ListRow(h)
    .key(key)
    .children(
      h.span.class("w-16 shrink-0 font-mono text-[12px] text-muted-foreground").children(when),
      h.span.class("min-w-0 flex-1 truncate text-[13.5px]").children(what),
      h.span.class("shrink-0 font-mono text-[12.5px] tabular-nums text-warn").children(figure),
    );
}

/** The line, opening on who was out and the weeks it turned; nothing where the league cannot say who was out. */
export function InjuryCost<M>(h: Html.H<M>, { luck }: { luck: SeasonLuck }) {
  const injuries = luck.injuries;

  if (!injuries) return null;

  return Disclosure(h, {
    summary: [injuryLine(injuries)],
    children: [
      h.div
        .class("flex flex-col")
        .children(
          injuries.absences.length === 0 && Row(h, "none", "", "Nobody out hurt", ""),
          ...injuries.absences.map((absence) => Row(h, absence.player_id, `${absence.missed} out`, absence.player, outFor(absence))),
          ...injuries.flipped.map((cost) =>
            Row(h, `wk-${cost.week}`, `Wk ${cost.week}`, cost.categories.join(", ") || "—", turned(cost)),
          ),
        ),
    ],
  });
}
