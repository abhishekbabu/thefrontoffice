/**
 * The playoff race this week, answer first: your place in a line — what this
 * week's results clinch or end, and your chance from the season simulated —
 * then, behind one expand, your every scenario and each other team in one
 * line, those this week can settle first, a tap opening its scenarios with
 * their chances. Renders nothing once the regular season is over (the race
 * is null).
 */
import { Html } from "@effect/ui/html";
import { Schema } from "effect";
import { AsyncResult } from "effect/reactivity";
import { grouped, hasConditions, scenarioLine, split, STATUS, type PlayoffRace } from "@/components/league/season/race-lines";
import { Badge } from "@/components/ui/badge";
import { Card, CardHeader } from "@/components/ui/card";
import { Disclosure } from "@/components/ui/overlays/disclosure";
import { Loading } from "@/components/ui/state";
import { percent } from "@/lib/format";
import { GetRace } from "@/lib/queries/luck";

type RaceTeam = PlayoffRace["teams"][number];

/** The page's gutter, kept by the card itself so a season without a race leaves no gap above the luck. */
const GUTTER = "px-5 pt-5 max-md:px-4 max-md:pt-4";

const ROW ="flex items-center gap-2 px-4 py-2 text-[13px] max-md:min-h-11";

function chance(team: RaceTeam): string {
  return team.playoffs === null || team.playoffs === undefined ? "" : percent(team.playoffs);
}

/** A team's status on a pill, where it has one to say: an open place says so in its line alone. */
function Status<M>(h: Html.H<M>, team: RaceTeam) {
  const status = STATUS[team.status];

  return team.status !== "open" && Badge(h, { variant: status.variant, appearance: "status" }).children(status.word);
}

function TeamSummary<M>(h: Html.H<M>, team: RaceTeam) {
  return [
    h.span.class("w-24 shrink-0 truncate font-medium max-md:w-20").children(team.name),
    h.span.class("w-9 shrink-0 font-mono text-[11px] text-muted-foreground").children(team.record),
    Status(h, team),
    h.span.class("min-w-0 flex-1 truncate text-muted-foreground").children(team.line),
    h.span.class("w-10 shrink-0 text-right font-mono text-[12px] tabular-nums text-muted-foreground").children(chance(team)),
  ];
}

function Scenarios<M>(h: Html.H<M>, team: RaceTeam) {
  return h.ul
    .class("flex flex-col gap-1 px-4 pb-2.5 text-[12.5px] text-muted-foreground")
    .children(team.scenarios.map((scenario) => h.li.key(`${scenario.target}-${scenario.way}`).children(scenarioLine(scenario))));
}

function TeamRow<M>(h: Html.H<M>, team: RaceTeam) {
  if (!hasConditions(team)) return h.div.key(team.team_id).class(ROW).children(TeamSummary(h, team));

  return h.details
    .key(team.team_id)
    .class("border-t border-border first:border-t-0")
    .children(h.summary.class(`${ROW} cursor-pointer list-none hover:bg-muted`).children(TeamSummary(h, team)), Scenarios(h, team));
}

/** The answer and every team's race, in one card. */
export function RaceView<M>(h: Html.H<M>, { race }: { race: PlayoffRace }) {
  const mine = race.teams.find((team) => team.mine);
  const { listed, open } = grouped(race);
  const worth = split(race);

  return Card(h).children(
    CardHeader(h).children(
      h.span("Playoff race"),
      h.span(`${race.spots} spots${race.byes ? ` · ${race.byes} byes` : ""}${race.final ? " · last week" : ""}`),
    ),
    mine &&
      h.div
        .class("flex flex-wrap items-center gap-x-2 gap-y-1 px-4 pt-3 pb-1")
        .children(
          Status(h, mine),
          h.p
            .class("min-w-0 font-display text-[17px] font-semibold tracking-tight")
            .children(chance(mine) ? `${mine.line} · ${chance(mine)}` : mine.line),
        ),
    worth && h.p.class("px-4 pb-2 font-mono text-[11px] text-muted-foreground").children(worth),
    Disclosure(h, {
      summary: [teamsSummary(listed.length + open.length, listed.filter((team) => team.live).length)],
      children: [
        mine && hasConditions(mine) && Scenarios(h, mine),
        h.div.class("flex flex-col border-t border-border").children([...listed, ...open].map((team) => TeamRow(h, team))),
      ],
    }),
  );
}

/** "9 other teams · 4 live": how many this week's results can settle, where any. */
function teamsSummary(teams: number, live: number): string {
  return live ? `${teams} other teams · ${live} live` : `${teams} other teams`;
}

/** The race, fetched on its own: a held place while it loads, nothing where the season has none. */
export const RaceCard = Html.component({
  name: "RaceCard",
  props: Schema.Struct({ competition: Schema.String, league: Schema.String }),
  model: Schema.Null,
  message: Schema.Never,
  queries: {
    race: { query: GetRace, args: ({ props }) => ({ competition: props.competition, league: props.league }) },
  },
  restore: false,
}).make({
  init: () => null,
  update: {},
  view: (h) => {
    const result = h.queries.race;

    // Held open while it loads, so the luck below is not pushed down when it arrives.
    if (AsyncResult.isInitial(result)) return h.div.class(GUTTER).children(Card(h).children(Loading(h, { lines: 2 })));

    const race = AsyncResult.isSuccess(result) ? result.value : null;

    if (race === null || race.teams.length === 0) return h.div.class("contents");

    return h.div.class(GUTTER).children(RaceView(h, { race }));
  },
});
