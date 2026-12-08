/**
 * Luck over the season played: the verdict first, then the strip it rests on.
 *
 * All-play is your record had you played every team every week; luck is the
 * wins your record has over the rate that earns, so a 2-4 team at .500 all-play
 * is unlucky rather than bad. Lineup % is what your lineups got of the best
 * ones the same players allowed.
 */
import type { Html } from "@effect/ui/html";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { StatCells } from "@/components/ui/stat";
import type { Variant } from "@/lib/tone";
import { luckValue, verdict, type SeasonLuck, type TeamLuck } from "@/components/league/season/figures";
import { InjuryCost } from "@/components/league/season/injuries";
import type { Stat } from "@/lib/types";

type Fortune = NonNullable<SeasonLuck["fortune"]>;

const FORTUNE: Record<Fortune, { word: string; variant: Variant }> = {
  lucky: { word: "Lucky", variant: "info" },
  unlucky: { word: "Unlucky", variant: "warn" },
  even: { word: "Even", variant: "muted" },
};

function figure(label: string, value: string, tone: Stat["tone"] = "neutral"): Stat {
  return { label, value, tone, url: "", better: null, hint: "" };
}

/**
 * Luck and Lineup %, each where the league fills it: what the verdict above does not say. Record and all-play are
 * the verdict's own words ("2-4 with a .380 all-play"), so the strip does not say them again.
 */
export function strip(luck: SeasonLuck, mine: TeamLuck): Stat[] {
  const tone = luck.fortune === "lucky" ? "good" : luck.fortune === "unlucky" ? "warning" : "neutral";
  const share = luck.lineup?.share;

  return [
    mine.luck === null || mine.luck === undefined ? null : figure("Luck", luckValue(mine.luck), tone),
    share === null || share === undefined ? null : figure("Lineup", `${Math.floor(share * 100)}%`),
  ].filter((stat): stat is Stat => stat !== null);
}

/**
 * The verdict and the strip under it, in one card: on a phone, the first screen.
 * The verdict's word is a pill carrying it in text, never colour alone.
 */
export function LuckSummary<M>(h: Html.H<M>, { luck }: { luck: SeasonLuck }) {
  const mine = luck.teams.find((team) => team.mine);

  if (!mine) return null;

  const fortune = luck.fortune ? FORTUNE[luck.fortune] : null;

  return Card(h).children(
    h.div
      .class("flex flex-wrap items-center gap-x-2 gap-y-1 px-4 pt-3 pb-1")
      .children(
        fortune && Badge(h, { variant: fortune.variant, appearance: "status" }).children(fortune.word),
        h.p.class("font-display text-[17px] font-semibold tracking-tight").children(verdict(mine)),
        luck.through !== null &&
          luck.through !== undefined &&
          h.span.class("font-mono text-[11px] text-muted-foreground").children(`through wk ${luck.through}`),
      ),
    strip(luck, mine).length > 0 && StatCells(h, { stats: strip(luck, mine) }),
    InjuryCost(h, { luck }),
  );
}
